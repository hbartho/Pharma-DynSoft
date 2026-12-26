"""
Routes - PostgreSQL Implementation
"""
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from datetime import datetime, timezone
import os
import logging

from auth import check_new_password, revoke, hash_password, verify_password, create_access_token, get_current_user, generate_session_id, check_login_lockout, record_failed_login, clear_login_attempts
from models.user import User, UserCreate, UserLogin, Token, UserResponse
from services import two_factor

logger = logging.getLogger(__name__)
from services.sms_orange import SmsError
from typing import Optional, Union
from services import local_settings


class TwoFactorChallenge(BaseModel):
    two_factor_required: bool = True
    challenge_id: str
    phone_hint: str
    expires_in: int


class TwoFactorVerify(BaseModel):
    challenge_id: str
    code: str
    remember_device: bool = False


class TwoFactorResend(BaseModel):
    challenge_id: str


def _issue_token(data: dict, user: User, device_token: Optional[str] = None) -> Token:
    access_token = create_access_token(data=data, session_id=generate_session_id())
    return Token(access_token=access_token, token_type="bearer", user=user, device_token=device_token)


def _maybe_challenge(data: dict, user: User, phone: Optional[str], device_token: Optional[str] = None):
    """Admins / super admin avec 2FA activée : envoie le code SMS et renvoie le défi au lieu du jeton."""
    if not two_factor.required_for(data.get("role", "")):
        return None
    if not phone:
        logger.warning(f"2FA : aucun numéro de téléphone pour {user.email}, connexion refusée")
        raise HTTPException(status_code=403, detail="La connexion par code SMS est activée, mais ce compte administrateur n'a pas de numéro "
                            "de téléphone. Faites-le ajouter par un autre administrateur (Utilisateurs) ou par DynSoft.")
    if two_factor.device_trusted(device_token, user.id, phone):
        logger.info(f"2FA : appareil de confiance reconnu pour {user.email}")
        return None
    try:
        ch = two_factor.start_challenge({"data": data, "user": user.model_dump(mode="json")}, phone)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"2FA impossible : {e}. Corrigez le numéro de téléphone du compte.")
    except SmsError as e:
        raise HTTPException(status_code=503, detail=f"Envoi du code SMS impossible : {e}")
    except PermissionError as e:
        raise HTTPException(status_code=429, detail=str(e))
    return TwoFactorChallenge(**ch)

DATABASE_TYPE = os.environ.get("DATABASE_TYPE", "postgresql")

router = APIRouter(prefix="/auth", tags=["Authentication"])

class PasswordChange(BaseModel):
    current_password: str
    new_password: str

def normalize_user_data(user: dict) -> dict:
    """Normalise les données utilisateur pour la compatibilité avec l'ancien format"""
    # Si l'utilisateur a l'ancien format (name), le convertir
    if 'name' in user and 'first_name' not in user:
        name_parts = user['name'].split(' ', 1)
        user['first_name'] = name_parts[0]
        user['last_name'] = name_parts[1] if len(name_parts) > 1 else ''
    
    # Générer un code employé si absent
    if 'employee_code' not in user or not user.get('employee_code'):
        # Générer un code basé sur le rôle et un ID court
        role_prefix = {'admin': 'ADM', 'pharmacien': 'PHA', 'caissier': 'CAI'}.get(user.get('role', ''), 'EMP')
        user['employee_code'] = f"{role_prefix}-{user['id'][:4].upper()}"
    
    # Valeurs par défaut
    if 'first_name' not in user:
        user['first_name'] = 'Utilisateur'
    if 'last_name' not in user:
        user['last_name'] = ''
    
    return user

if DATABASE_TYPE == "postgresql":
    # ============ PostgreSQL Implementation ============
    from auth import require_admin
    from database.repositories import UserRepository
    from database.tenant_context import set_current_tenant, get_current_tenant, DEFAULT_TENANT
    from database.directory import get_directory_entry, upsert_directory_entry, is_tenant_active
    
    @router.post("/register", response_model=User)
    def register(user_data: UserCreate, current_user: dict = Depends(require_admin)):
        """Register a new user in the current pharmacy (Admin only)"""
        check_new_password(user_data.password)
        tenant = get_current_tenant()
        repo = UserRepository(tenant)
        email = user_data.email.strip().lower()
        
        directory_entry = get_directory_entry(email)
        if directory_entry:
            raise HTTPException(status_code=400, detail="Email already registered")
        existing_user = repo.get_by_email(email) or repo.get_by_email(user_data.email)
        if existing_user:
            raise HTTPException(status_code=400, detail="Email already registered")
        
        # Vérifier l'unicité du code employé
        existing_code = repo.get_by_employee_code(user_data.employee_code)
        if existing_code:
            raise HTTPException(status_code=400, detail="Ce code employé est déjà utilisé")
        
        user_dict = user_data.model_dump()
        password = user_dict.pop("password")
        hashed_password = hash_password(password)
        user_dict['password'] = hashed_password
        user_dict['email'] = email
        user_dict['tenant_id'] = tenant
        if not user_dict.get('name'):
            user_dict['name'] = f"{user_data.first_name} {user_data.last_name}".strip()
        
        result = repo.create(user_dict)
        upsert_directory_entry(email, tenant)
        result['tenant_id'] = tenant
        result = normalize_user_data(result)
        return User(**result)
    
    @router.post("/login", response_model=Union[Token, TwoFactorChallenge])
    def login(credentials: UserLogin, request: Request):
        """Login and get access token (multi-pharmacies: le tenant est détecté via l'email)"""
        email = credentials.email.strip().lower()
        # IP vue par le proxy (dernière entrée, ajoutée par l'ingress) : non falsifiable par le client contrairement à la première
        forwarded = request.headers.get("x-forwarded-for", "")
        client_ip = forwarded.split(",")[-1].strip() if forwarded else (request.client.host if request.client else "unknown")
        check_login_lockout(client_ip, email)
        directory_entry = get_directory_entry(email)
        
        # --- Super Admin (plateforme DynSoft) ---
        if directory_entry and directory_entry.get('is_super_admin'):
            if not directory_entry.get('password_hash') or not verify_password(credentials.password, directory_entry['password_hash']):
                record_failed_login(client_ip, email)
                raise HTTPException(status_code=401, detail="Incorrect email or password")
            clear_login_attempts(client_ip, email)
            
            token_data = {
                "sub": directory_entry['id'],
                "tenant_id": None,
                "role": "super_admin",
                "employee_code": "SUPER",
                "name": directory_entry.get('name') or "Super Admin",
                "email": email,
            }
            super_user = User(
                id=directory_entry['id'],
                email=email,
                first_name=directory_entry.get('name') or "Super",
                last_name="Admin" if not directory_entry.get('name') else "",
                employee_code="SUPER",
                role="super_admin",
                tenant_id="platform",
                is_active=True,
            )
            return _maybe_challenge(token_data, super_user, local_settings.get("SUPER_ADMIN_PHONE"), credentials.device_token) or _issue_token(token_data, super_user)
        
        # --- Utilisateur de pharmacie ---
        tenant_slug = directory_entry['tenant_slug'] if directory_entry and directory_entry.get('tenant_slug') else DEFAULT_TENANT
        
        if tenant_slug != DEFAULT_TENANT and not is_tenant_active(tenant_slug):
            raise HTTPException(status_code=403, detail="Cette pharmacie est désactivée. Contactez DynSoft.")
        
        set_current_tenant(tenant_slug)
        repo = UserRepository(tenant_slug)
        
        user = repo.get_by_email(credentials.email)
        if not user:
            user = repo.get_by_email(email)
        if not user or not verify_password(credentials.password, user['password']):
            record_failed_login(client_ip, email)
            raise HTTPException(status_code=401, detail="Incorrect email or password")
        clear_login_attempts(client_ip, email)
        
        # Vérifier si l'utilisateur est actif
        if user.get('is_active') == False:
            raise HTTPException(status_code=401, detail="Ce compte est désactivé")

        # En ligne (cloud), seuls les administrateurs se connectent ; les autres utilisent le serveur local de la pharmacie
        from database.tenant_context import FORCED_SCHEMA
        if not FORCED_SCHEMA and str(user.get('role') or '').lower() not in ('admin', 'super_admin'):
            raise HTTPException(status_code=403, detail="L'accès en ligne est réservé aux administrateurs. Connectez-vous depuis le serveur local de votre pharmacie.")
        
        # Normaliser les données utilisateur avant de créer le token
        user = normalize_user_data(user)
        
        token_data = {
            "sub": user['id'], 
            "tenant_id": tenant_slug,
            "role": user['role'],
            "employee_code": user.get('employee_code', '')
        }
        
        # Retirer le mot de passe de la réponse
        user_response = {k: v for k, v in user.items() if k != 'password'}
        
        # S'assurer que created_at est un datetime
        if isinstance(user_response.get('created_at'), str):
            user_response['created_at'] = datetime.fromisoformat(user_response['created_at'])
        elif user_response.get('created_at') is None:
            user_response['created_at'] = datetime.now(timezone.utc)
        
        # Ajouter tenant_id pour la compatibilité
        user_response['tenant_id'] = tenant_slug
        user_obj = User(**user_response)
        return _maybe_challenge(token_data, user_obj, user.get('phone'), credentials.device_token) or _issue_token(token_data, user_obj)

    @router.get("/2fa/status")
    def two_factor_status():
        """Indique si la double authentification est activée sur ce déploiement."""
        return {"enabled": two_factor.is_enabled(), "roles": sorted(two_factor.ROLES_WITH_2FA), "provider": two_factor.provider()}

    @router.post("/2fa/verify", response_model=Token)
    def two_factor_verify(payload: TwoFactorVerify, request: Request):
        """Vérifie le code SMS et délivre le jeton d'accès."""
        if not payload.code.strip().isdigit() or len(payload.code.strip()) != 6:
            raise HTTPException(status_code=400, detail="Le code doit comporter 6 chiffres")
        try:
            stored = two_factor.verify(payload.challenge_id, payload.code)
        except LookupError as e:
            raise HTTPException(status_code=410, detail=str(e))
        except PermissionError as e:
            raise HTTPException(status_code=429, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=401, detail=str(e))
        user = User(**stored["user"])
        device_token = two_factor.issue_device_token(user.id, stored["phone"]) if payload.remember_device else None
        return _issue_token(stored["data"], user, device_token)

    @router.post("/2fa/resend", response_model=TwoFactorChallenge)
    def two_factor_resend(payload: TwoFactorResend):
        try:
            return TwoFactorChallenge(**two_factor.resend(payload.challenge_id))
        except LookupError as e:
            raise HTTPException(status_code=410, detail=str(e))
        except PermissionError as e:
            raise HTTPException(status_code=429, detail=str(e))
        except SmsError as e:
            raise HTTPException(status_code=503, detail=f"Envoi du code SMS impossible : {e}")
    
    @router.get("/me", response_model=UserResponse)
    def get_current_user_info(current_user: dict = Depends(get_current_user)):
        """Get current user information"""
        if current_user.get('role') == 'super_admin':
            return UserResponse(
                id=current_user['user_id'],
                email=current_user.get('email') or '',
                first_name=current_user.get('name') or 'Super',
                last_name='Admin',
                employee_code='SUPER',
                role='super_admin',
                tenant_id='platform',
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
        
        repo = UserRepository()
        
        user = repo.get_by_id_str(current_user['user_id'])
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Retirer le mot de passe
        user = {k: v for k, v in user.items() if k != 'password'}
        
        if isinstance(user.get('created_at'), str):
            user['created_at'] = datetime.fromisoformat(user['created_at'])
        
        if 'is_active' not in user:
            user['is_active'] = True
        
        # Ajouter tenant_id pour la compatibilité
        user['tenant_id'] = get_current_tenant()
        
        # Normaliser les données utilisateur
        user = normalize_user_data(user)
        
        return UserResponse(**user)
    
    @router.put("/change-password")
    def change_password(password_data: PasswordChange, current_user: dict = Depends(get_current_user)):
        """Change the current user's password"""
        repo = UserRepository()
        
        user = repo.get_by_id_str(current_user['user_id'])
        if not user:
            raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
        
        # Vérifier le mot de passe actuel
        if not verify_password(password_data.current_password, user['password']):
            raise HTTPException(status_code=400, detail="Mot de passe actuel incorrect")
        
        # Valider le nouveau mot de passe
        check_new_password(password_data.new_password)
        
        # Mettre à jour le mot de passe
        import uuid
        new_hashed_password = hash_password(password_data.new_password)
        repo.update(uuid.UUID(current_user['user_id']), {"password": new_hashed_password})
        
        # Toutes les sessions ouvertes avec l'ancien mot de passe sont fermées ; celle-ci continue avec un nouveau jeton
        revoke(f"u:{current_user['tenant_id']}:{current_user['user_id']}")
        if current_user.get("session_id"):
            revoke(f"s:{current_user['session_id']}")
        access_token = create_access_token(
            {"sub": current_user["user_id"], "tenant_id": current_user["tenant_id"], "role": current_user["role"],
             "employee_code": current_user.get("employee_code") or ""}, session_id=generate_session_id())
        return {"message": "Mot de passe mis à jour. Les autres appareils sont déconnectés.", "access_token": access_token}
    
    @router.post("/logout")
    def logout(current_user: dict = Depends(get_current_user)):
        """Ferme la session : son jeton est refusé ensuite, même s'il n'a pas expiré."""
        if current_user.get('session_id'):
            revoke(f"s:{current_user['session_id']}")
        return {"message": "Déconnexion réussie"}
    
    @router.get("/verify-session")
    def verify_session(current_user: dict = Depends(get_current_user)):
        """Verify if the current session is still valid"""
        return {"valid": True, "user_id": current_user['user_id']}

