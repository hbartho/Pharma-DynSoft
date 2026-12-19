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
LOCKOUT_WINDOW_SECONDS = 15 * 60



def _login_key(ip: str, email: str) -> str:
    return f"{ip}:{email}"[:300]


def _login_session():
    from database.config import db_manager
    return db_manager.get_master_session()


def check_login_lockout(ip: str, email: str):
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
        if row.count >= MAX_LOGIN_ATTEMPTS:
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
    to_encode.update({"exp": expire})
    if session_id:
        to_encode.update({"session_id": session_id})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# PostgreSQL Implementation
from fastapi import Request
from database.repositories import UserRepository
from database.tenant_context import set_current_tenant, DEFAULT_TENANT
from database.directory import is_mirror_tenant, is_tenant_active

async def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get the current authenticated user from JWT token"""
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        tenant_id: str = payload.get("tenant_id") or DEFAULT_TENANT
        role: str = payload.get("role")
        employee_code: str = payload.get("employee_code")
        session_id: str = payload.get("session_id")
        
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid authentication credentials")
        
        if role == "super_admin":
            path = request.url.path if request else ""
            if not (path.startswith("/api/platform") or path.startswith("/api/auth")):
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
        
        return {
            "user_id": user_id, 
            "tenant_id": tenant_id, 
            "role": role,
            "employee_code": employee_code,
            "session_id": session_id,
            "name": user.get("name", user.get("email", "Unknown")),
            "email": user.get("email")
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def require_open_shift(current_user: dict = Depends(get_current_user)):
    """Dependency to require an open shift for operations (Admins exempt : leurs ventes ne sont rattachées à aucun shift)."""
    if current_user.get('role') == 'admin':
        return current_user

    from database.repositories_extended import ShiftRepository
    repo = ShiftRepository()
    
    user_id = current_user.get('user_id')
    open_shift = await run_in_threadpool(repo.get_active_by_user_str, user_id)
    
    if not open_shift:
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

async def require_admin(current_user: dict = Depends(get_current_user)):
    """Dependency to check if user is admin"""
    if current_user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
