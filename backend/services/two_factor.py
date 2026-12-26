"""Double authentification (2FA) par SMS pour les admins / super admin.

Activation au déploiement : TWO_FACTOR_ENABLED=true|false.
TWO_FACTOR_SMS_PROVIDER=orange (défaut) | console (le code est journalisé côté serveur — tests / preview uniquement).
"""
import hmac
import hashlib
import logging
import secrets
import time
from typing import Any, Dict, Optional

from services import sms_orange
from services import local_settings

logger = logging.getLogger(__name__)

TTL_SECONDS = 300
MAX_ATTEMPTS = 5
RESEND_COOLDOWN = 45
MAX_RESENDS = 3            # nouveaux codes par connexion, sans remise à zéro des essais
MAX_ERRORS_PER_PHONE = 10  # codes faux par numéro sur 15 min, toutes connexions confondues
MAX_SMS_PER_PHONE = 8      # SMS envoyés par numéro sur 15 min
ROLES_WITH_2FA = {"admin", "super_admin"}

from datetime import datetime, timedelta, timezone


def _session():
    from database.config import db_manager
    return db_manager.get_master_session()


def is_enabled() -> bool:
    return local_settings.get("TWO_FACTOR_ENABLED", "false").lower() in ("1", "true", "yes", "on")


def provider() -> str:
    return local_settings.get("TWO_FACTOR_SMS_PROVIDER", "orange").lower() or "orange"


def required_for(role: str) -> bool:
    return is_enabled() and role in ROLES_WITH_2FA


def check_phone(role: str, phone: Optional[str]):
    """Refuse (400) un administrateur sans numéro valide quand la connexion par SMS est activée : il ne pourrait plus entrer."""
    if not required_for(role):
        return
    from fastapi import HTTPException
    try:
        sms_orange.normalize_phone(phone or "")
    except ValueError:
        raise HTTPException(status_code=400, detail="La connexion par code SMS est activée : un administrateur doit avoir un numéro de téléphone valide")


def warn_admins_without_phone():
    """Au démarrage d'un serveur local : signale dans le journal les administrateurs qui ne pourront pas se connecter."""
    from database.tenant_context import DEFAULT_TENANT, FORCED_SCHEMA
    if not is_enabled() or not FORCED_SCHEMA:
        return
    try:
        from database.repositories import UserRepository
        for u in UserRepository(DEFAULT_TENANT).get_all():
            if u.get("role") == "admin" and not (u.get("phone") or "").strip():
                logger.warning(f"2FA : {u['email']} n'a pas de numéro de téléphone et ne pourra pas se connecter "
                               "(dépannage : scripts/telephone_admin.py)")
    except Exception as e:
        logger.warning(f"2FA : contrôle des téléphones impossible ({e.__class__.__name__})")


def _check_limits(phone: str, sending: bool = True):
    """PermissionError si ce numéro a reçu trop de codes ou essuyé trop de codes faux récemment."""
    from fastapi import HTTPException
    from auth import check_login_lockout
    try:
        check_login_lockout("2fa-code", phone, MAX_ERRORS_PER_PHONE)
        if sending:
            check_login_lockout("2fa-sms", phone, MAX_SMS_PER_PHONE)
    except HTTPException as e:
        raise PermissionError(e.detail)


def _pepper() -> bytes:
    from config import SECRET_KEY
    return SECRET_KEY.encode()


def _digest(challenge_id: str, code: str) -> str:
    return hmac.new(_pepper(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _purge(session):
    from database.models_master import TwoFactorChallenge
    session.query(TwoFactorChallenge).filter(TwoFactorChallenge.expires_at <= datetime.now(timezone.utc)).delete(synchronize_session=False)


def _deliver(phone: str, code: str):
    text = f"DynPharma : votre code de connexion est {code}. Valable 5 minutes. Ne le partagez pas."
    if provider() == "console":
        logger.warning(f"[2FA console] code pour {phone[:7]}… : {code}")
        return
    sms_orange.send_sms(phone, text)


def phone_hint(phone: str) -> str:
    return f"{phone[:4]} ••• •• {phone[-2:]}" if len(phone) >= 8 else "•••"


def start_challenge(payload: Dict[str, Any], phone_raw: str) -> Dict[str, Any]:
    """Crée un défi (payload = données à restituer après vérification) et envoie le code. ValueError / SmsError possibles."""
    from database.models_master import TwoFactorChallenge
    from auth import record_failed_login
    phone = sms_orange.normalize_phone(phone_raw)
    _check_limits(phone)
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge_id = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    with _session() as session:
        _purge(session)
        session.add(TwoFactorChallenge(
            id=challenge_id, digest=_digest(challenge_id, code), payload=payload, phone=phone,
            attempts=0, sent_at=now, expires_at=now + timedelta(seconds=TTL_SECONDS),
        ))
    try:
        _deliver(phone, code)
    except Exception:
        with _session() as session:
            session.query(TwoFactorChallenge).filter(TwoFactorChallenge.id == challenge_id).delete(synchronize_session=False)
        raise
    record_failed_login("2fa-sms", phone)
    return {"challenge_id": challenge_id, "phone_hint": phone_hint(phone), "expires_in": TTL_SECONDS}


def resend(challenge_id: str) -> Dict[str, Any]:
    from database.models_master import TwoFactorChallenge
    from auth import record_failed_login
    now = datetime.now(timezone.utc)
    with _session() as session:
        _purge(session)
        ch = session.query(TwoFactorChallenge).filter(TwoFactorChallenge.id == challenge_id).with_for_update().first()
        if not ch:
            raise LookupError("Session de vérification expirée, reconnectez-vous")
        elapsed = (now - ch.sent_at).total_seconds()
        if elapsed < RESEND_COOLDOWN:
            raise PermissionError(f"Patientez {int(RESEND_COOLDOWN - elapsed)} s avant un nouvel envoi")
        resends = int((ch.payload or {}).get("resends", 0))
        if resends >= MAX_RESENDS or ch.attempts >= MAX_ATTEMPTS:
            raise PermissionError("Trop de tentatives, reconnectez-vous")
        _check_limits(ch.phone)
        code = f"{secrets.randbelow(1_000_000):06d}"
        # Les essais déjà faits restent comptés : redemander un code ne donne pas cinq essais de plus
        ch.digest, ch.sent_at, ch.expires_at = _digest(challenge_id, code), now, now + timedelta(seconds=TTL_SECONDS)
        ch.payload = {**(ch.payload or {}), "resends": resends + 1}
        phone = ch.phone
    _deliver(phone, code)
    record_failed_login("2fa-sms", phone)
    return {"challenge_id": challenge_id, "phone_hint": phone_hint(phone), "expires_in": TTL_SECONDS}


TRUSTED_DEVICE_DAYS = 30


def issue_device_token(user_id: str, phone: str) -> str:
    """Jeton « appareil de confiance » (30 jours), lié à l'utilisateur et à son numéro."""
    import jwt
    from config import SECRET_KEY, ALGORITHM
    now = int(time.time())
    payload = {
        "purpose": "trusted_device", "sub": str(user_id),
        "ph": hashlib.sha256(_pepper() + phone.encode()).hexdigest()[:16],
        "iat": now, "exp": now + TRUSTED_DEVICE_DAYS * 86400,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def device_trusted(token: Optional[str], user_id: str, phone: str) -> bool:
    if not token:
        return False
    import jwt
    from config import SECRET_KEY, ALGORITHM
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return False
    try:
        normalized = sms_orange.normalize_phone(phone)
    except ValueError:
        return False
    expected_ph = hashlib.sha256(_pepper() + normalized.encode()).hexdigest()[:16]
    return (
        payload.get("purpose") == "trusted_device"
        and payload.get("sub") == str(user_id)
        and hmac.compare_digest(payload.get("ph", ""), expected_ph)
    )


def verify(challenge_id: str, code: str) -> Optional[Dict[str, Any]]:
    """Retourne le payload si le code est bon ; LookupError (expiré), PermissionError (trop d'essais), ValueError (code faux)."""
    from database.models_master import TwoFactorChallenge
    from auth import clear_login_attempts, record_failed_login
    wrong_for = None
    with _session() as session:
        _purge(session)
        ch = session.query(TwoFactorChallenge).filter(TwoFactorChallenge.id == challenge_id).with_for_update().first()
        if not ch:
            raise LookupError("Code expiré, reconnectez-vous")
        _check_limits(ch.phone, sending=False)
        if ch.attempts >= MAX_ATTEMPTS:
            session.delete(ch)
            session.commit()
            raise PermissionError("Trop de tentatives, reconnectez-vous")
        ch.attempts += 1
        if not hmac.compare_digest(ch.digest, _digest(challenge_id, code.strip())):
            wrong_for = ch.phone  # l'essai raté est enregistré à la fin du bloc, puis l'appel est refusé
        else:
            payload, phone = dict(ch.payload or {}), ch.phone
            payload.pop("resends", None)
            session.delete(ch)
    if wrong_for:
        record_failed_login("2fa-code", wrong_for)
        raise ValueError("Code incorrect")
    clear_login_attempts("2fa-code", phone)
    clear_login_attempts("2fa-sms", phone)
    return {**payload, "phone": phone}
