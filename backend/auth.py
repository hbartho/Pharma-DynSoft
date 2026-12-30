"""
Authentication Module - PostgreSQL Only
"""
from fastapi import Depends, HTTPException
from starlette.concurrency import run_in_threadpool
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from passlib.context import CryptContext
from datetime import datetime, timezone, timedelta
import jwt
import uuid
from typing import List
from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

# ==================== Protection anti-brute force (login) ====================

MAX_LOGIN_ATTEMPTS = 5
MIN_PASSWORD_LENGTH = 8
LOCKOUT_WINDOW_SECONDS = 15 * 60



def _login_key(ip: str, email: str) -> str:
    return f"{ip}:{email}"[:300]


def _login_session():
    from database.config import db_manager
    return db_manager.get_master_session()


def check_new_password(password: str):
    """Longueur minimale de tout nouveau mot de passe (les anciens, plus courts, restent acceptés à la connexion)."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=400, detail=f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères")


def check_login_lockout(ip: str, email: str, limit: int = MAX_LOGIN_ATTEMPTS):
    """Lève 429 si trop de tentatives échouées récentes pour ce couple IP+email (état partagé entre workers)."""
    from database.models_master import LoginFailure
    now = datetime.now(timezone.utc)
    with _login_session() as session:
        row = session.query(LoginFailure).filter(LoginFailure.key == _login_key(ip, email)).first()
        if not row:
            return
        if (now - row.first_at).total_seconds() >= LOCKOUT_WINDOW_SECONDS:
            session.delete(row)
            return
        if row.count >= limit:
            remaining = int((LOCKOUT_WINDOW_SECONDS - (now - row.first_at).total_seconds()) / 60) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Trop de tentatives échouées. Réessayez dans {remaining} minute(s)."
            )


def record_failed_login(ip: str, email: str):
    from database.models_master import LoginFailure
    now = datetime.now(timezone.utc)
    key = _login_key(ip, email)
    with _login_session() as session:
        row = session.query(LoginFailure).filter(LoginFailure.key == key).with_for_update().first()
        if row and (now - row.first_at).total_seconds() < LOCKOUT_WINDOW_SECONDS:
            row.count += 1
            row.last_at = now
        elif row:
            row.count, row.first_at, row.last_at = 1, now, now
        else:
            session.add(LoginFailure(key=key, count=1, first_at=now, last_at=now))
        # nettoyage opportuniste des entrées expirées
        session.query(LoginFailure).filter(LoginFailure.last_at < now - timedelta(seconds=LOCKOUT_WINDOW_SECONDS)).delete(synchronize_session=False)


def clear_login_attempts(ip: str, email: str):
    from database.models_master import LoginFailure
    with _login_session() as session:
        session.query(LoginFailure).filter(LoginFailure.key == _login_key(ip, email)).delete(synchronize_session=False)

# ==================== Sessions révoquées ====================

import time as _time
import logging as _logging

REVOKED_CACHE_SECONDS = 20
_revoked = {"at": 0.0, "keys": {}}


def _revoked_keys() -> dict:
    """Clés révoquées, relues en base toutes les 20 s (partagé entre workers)."""
    if _time.time() - _revoked["at"] > REVOKED_CACHE_SECONDS:
        from database.models_master import RevokedSession
        try:
            limit = datetime.now(timezone.utc) - timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
            with _login_session() as session:
                rows = session.query(RevokedSession).filter(RevokedSession.revoked_at > limit).all()
                _revoked["keys"] = {r.key: r.revoked_at for r in rows}
        except Exception as e:
            _logging.getLogger(__name__).warning(f"Lecture des sessions révoquées impossible : {e}")
        _revoked["at"] = _time.time()
    return _revoked["keys"]


def revoke(key: str):
    """Ferme une session (s:<session_id>) ou toutes celles d'un compte ouvertes avant maintenant (u:<commerce>:<id>)."""
    from database.models_master import RevokedSession
    now = datetime.now(timezone.utc).replace(microsecond=0)
    with _login_session() as session:
        row = session.query(RevokedSession).filter(RevokedSession.key == key[:200]).first()
        if row:
            row.revoked_at = now
        else:
            session.add(RevokedSession(key=key[:200], revoked_at=now))
        session.query(RevokedSession).filter(
            RevokedSession.revoked_at < now - timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)).delete(synchronize_session=False)
    _revoked_keys()[key[:200]] = now


def is_revoked(session_id, tenant_id, user_id, iat) -> bool:
    keys = _revoked_keys()
    if session_id and f"s:{session_id}" in keys:
        return True
    cut = keys.get(f"u:{tenant_id}:{user_id}")
    return bool(cut and (iat is None or iat < cut.timestamp()))


# Role hierarchy for RBAC
ROLE_HIERARCHY = {
    "admin": 3,
    "pharmacien": 2,
    "caissier": 1
}

def hash_password(password: str) -> str:
    """Hash a password"""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return pwd_context.verify(plain_password, hashed_password)

def generate_session_id() -> str:
    """Generate a unique session ID"""
    return str(uuid.uuid4())

def create_access_token(data: dict, session_id: str = None) -> str:
    """Create a JWT access token with session ID"""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    if session_id:
        to_encode.update({"session_id": session_id})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# PostgreSQL Implementation
from fastapi import Request
from database.repositories import UserRepository
from database.tenant_context import set_current_tenant, DEFAULT_TENANT
from database.directory import is_mirror_tenant, is_tenant_active
from services import page_access, shift_presence

def _decode_access_token(token: str) -> dict:
    """Jeton d'accès valide. Les autres jetons signés par le serveur (appareil de confiance…) n'ouvrent pas de session."""
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    if payload.get("purpose") or not payload.get("sub") or not payload.get("role"):
        raise jwt.InvalidTokenError("Ce jeton n'ouvre pas de session")
    return payload


def active_admin_from_token(token: str, method: str, path: str) -> dict:
    """Contenu du jeton d'un administrateur encore en droit d'agir (session ouverte, commerce et compte actifs, rôle
    et pages relus en base), sinon None. Utilisé avant de transmettre une action au serveur local."""
    try:
        payload = _decode_access_token(token)
    except jwt.InvalidTokenError:
        return None
    slug, user_id = payload.get("tenant_id"), payload["sub"]
    if not slug or payload["role"] == "super_admin" or is_revoked(payload.get("session_id"), slug, user_id, payload.get("iat")):
        return None
    if not is_tenant_active(slug):
        return None
    user = UserRepository(slug).get_by_id_str(user_id)
    if not user or user.get("is_active") is False or user.get("role") != "admin":
        return None
    if not page_access.allowed(method, path, "admin", user.get("permissions")):
        return None
    return {**payload, "email": user.get("email"), "employee_code": user.get("employee_code") or payload.get("employee_code")}


async def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get the current authenticated user from JWT token"""
    try:
        token = credentials.credentials
        payload = _decode_access_token(token)
        user_id: str = payload.get("sub")
        tenant_id: str = payload.get("tenant_id") or DEFAULT_TENANT
        role: str = payload.get("role")
        employee_code: str = payload.get("employee_code")
        session_id: str = payload.get("session_id")
        
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid authentication credentials")
        
        if is_revoked(session_id, tenant_id, user_id, payload.get("iat")):
            raise HTTPException(status_code=401, detail="Session fermée. Veuillez vous reconnecter.")

        if role == "super_admin":
            path = request.url.path if request else ""
            # Page Paramètres seulement : réglages techniques du serveur local et paramètres du commerce, aucune autre donnée
            if not path.startswith(("/api/platform", "/api/auth", "/api/setup/", "/api/cloud-sync/local/")) and path != "/api/settings":
                raise HTTPException(status_code=403, detail="Compte plateforme: accès réservé à la gestion des pharmacies")
            return {
                "user_id": user_id,
                "tenant_id": None,
                "role": "super_admin",
                "employee_code": "SUPER",
                "session_id": session_id,
                "name": payload.get("name", "Super Admin"),
                "email": payload.get("email")
            }
        
        # Positionner le tenant courant pour toute la requête
        set_current_tenant(tenant_id)

        # Pharmacie désactivée (cloud ou local) : les sessions ouvertes sont coupées
        if tenant_id != DEFAULT_TENANT and not is_tenant_active(tenant_id):
            raise HTTPException(status_code=403, detail="TENANT_DISABLED: cette pharmacie est désactivée. Contactez DynSoft.")
        
        # Copie cloud alimentée par le serveur local de la pharmacie : consultation seule
        if request is not None and request.method in ("POST", "PUT", "PATCH", "DELETE") \
                and not request.url.path.startswith(("/api/auth/", "/api/cloud-sync/remote/", "/api/supplies/import/preview")) and not getattr(request.state, "relay_bypass", False) \
                and is_mirror_tenant(tenant_id):
            raise HTTPException(
                status_code=423,
                detail="MIRROR_READONLY: cette pharmacie est synchronisée depuis son serveur local. La version cloud est en consultation seule."
            )
        
        # Vérifier que l'utilisateur existe
        repo = UserRepository(tenant_id)
        user = await run_in_threadpool(repo.get_by_id_str, user_id)
        if not user:
            raise HTTPException(status_code=401, detail="Utilisateur non trouvé")
        if user.get("is_active") is False:
            raise HTTPException(status_code=401, detail="Ce compte est désactivé")
        
        # Pages cochées dans « Configuration Accès » : contrôlées ici, pas seulement à l'écran
        role = user.get("role") or role
        route = request.scope.get("route") if request is not None else None
        if route is not None and not page_access.allowed(request.method, route.path, role, user.get("permissions")):
            raise HTTPException(status_code=403, detail=page_access.DENIED)

        # Pharmacien ou caissier sans caisse ouverte : même blocage que l'écran « Accès restreint »
        if route is not None and role != "admin" and page_access.needs_presence(request.method, route.path):
            reason = await run_in_threadpool(shift_presence.off_duty_reason, user_id)
            if reason:
                raise HTTPException(status_code=403, detail=f"Accès restreint : {reason}")

        # Rôle et code lus en base à chaque requête : un changement de rôle s'applique tout de suite
        return {
            "user_id": user_id, 
            "tenant_id": tenant_id, 
            "role": role,
            "employee_code": user.get("employee_code") or employee_code,
            "session_id": session_id,
            "name": user.get("name", user.get("email", "Unknown")),
            "email": user.get("email")
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def require_open_shift(current_user: dict = Depends(get_current_user)):
    """Dependency to require an open shift for operations (un admin peut vendre sans shift ; s'il en a un d'ouvert, ses ventes y comptent)."""
    from database.repositories_extended import ShiftRepository
    repo = ShiftRepository()
    
    user_id = current_user.get('user_id')
    open_shift = await run_in_threadpool(repo.get_active_by_user_str, user_id)
    
    if not open_shift:
        if current_user.get('role') == 'admin':
            return current_user
        raise HTTPException(
            status_code=403,
            detail="SHIFT_REQUIRED: Vous devez ouvrir un shift de caisse avant de pouvoir effectuer cette opération."
        )
    
    current_user['shift_id'] = open_shift.get('id')
    return current_user


# Common functions
def require_role(allowed_roles: List[str]):
    """Dependency to check if user has required role"""
    async def role_checker(current_user: dict = Depends(get_current_user)):
        if current_user['role'] not in allowed_roles:
            raise HTTPException(
                status_code=403, 
                detail=f"Permission denied. Required role: {', '.join(allowed_roles)}"
            )
        return current_user
    return role_checker

async def require_super_admin(current_user: dict = Depends(get_current_user)):
    """Compte plateforme DynSoft uniquement"""
    if current_user.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Accès réservé au Super Admin DynSoft")
    return current_user

async def require_admin(current_user: dict = Depends(get_current_user)):
    """Dependency to check if user is admin"""
    if current_user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
