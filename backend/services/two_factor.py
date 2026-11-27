"""Double authentification (2FA) par SMS pour les admins / super admin.

Activation au déploiement : TWO_FACTOR_ENABLED=true|false.
TWO_FACTOR_SMS_PROVIDER=orange (défaut) | console (le code est journalisé côté serveur — tests / preview uniquement).
"""
import os
import hmac
import hashlib
import logging
import secrets
import threading
import time
from typing import Any, Dict, Optional

from services import sms_orange
from services import local_settings

logger = logging.getLogger(__name__)

TTL_SECONDS = 300
MAX_ATTEMPTS = 5
RESEND_COOLDOWN = 45
ROLES_WITH_2FA = {"admin", "super_admin"}

_challenges: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()


def is_enabled() -> bool:
    return local_settings.get("TWO_FACTOR_ENABLED", "false").lower() in ("1", "true", "yes", "on")


def provider() -> str:
    return local_settings.get("TWO_FACTOR_SMS_PROVIDER", "orange").lower() or "orange"


def required_for(role: str) -> bool:
    return is_enabled() and role in ROLES_WITH_2FA


def _pepper() -> bytes:
    return (os.environ.get("JWT_SECRET") or os.environ.get("SECRET_KEY") or "dynsoft-2fa").encode()


def _digest(challenge_id: str, code: str) -> str:
    return hmac.new(_pepper(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _purge():
    now = time.time()
    for cid in [c for c, ch in _challenges.items() if ch["expires_at"] <= now]:
        _challenges.pop(cid, None)


def _deliver(phone: str, code: str):
    text = f"DynSoft Pharma : votre code de connexion est {code}. Valable 5 minutes. Ne le partagez pas."
    if provider() == "console":
        logger.warning(f"[2FA console] code pour {phone[:7]}… : {code}")
        return
    sms_orange.send_sms(phone, text)


def phone_hint(phone: str) -> str:
    return f"{phone[:4]} ••• •• {phone[-2:]}" if len(phone) >= 8 else "•••"


def start_challenge(payload: Dict[str, Any], phone_raw: str) -> Dict[str, Any]:
    """Crée un défi (payload = données à restituer après vérification) et envoie le code. ValueError / SmsError possibles."""
    phone = sms_orange.normalize_phone(phone_raw)
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge_id = secrets.token_urlsafe(24)
    with _lock:
        _purge()
        _challenges[challenge_id] = {
            "digest": _digest(challenge_id, code), "payload": payload, "phone": phone,
            "attempts": 0, "expires_at": time.time() + TTL_SECONDS, "sent_at": time.time(),
        }
    try:
        _deliver(phone, code)
    except Exception:
        with _lock:
            _challenges.pop(challenge_id, None)
        raise
    return {"challenge_id": challenge_id, "phone_hint": phone_hint(phone), "expires_in": TTL_SECONDS}


def resend(challenge_id: str) -> Dict[str, Any]:
    with _lock:
        _purge()
        ch = _challenges.get(challenge_id)
        if not ch:
            raise LookupError("Session de vérification expirée, reconnectez-vous")
        if time.time() - ch["sent_at"] < RESEND_COOLDOWN:
            raise PermissionError(f"Patientez {int(RESEND_COOLDOWN - (time.time() - ch['sent_at']))} s avant un nouvel envoi")
        code = f"{secrets.randbelow(1_000_000):06d}"
        ch.update(digest=_digest(challenge_id, code), attempts=0, sent_at=time.time(), expires_at=time.time() + TTL_SECONDS)
        phone = ch["phone"]
    _deliver(phone, code)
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
    with _lock:
        _purge()
        ch = _challenges.get(challenge_id)
        if not ch:
            raise LookupError("Code expiré, reconnectez-vous")
        if ch["attempts"] >= MAX_ATTEMPTS:
            _challenges.pop(challenge_id, None)
            raise PermissionError("Trop de tentatives, reconnectez-vous")
        ch["attempts"] += 1
        if not hmac.compare_digest(ch["digest"], _digest(challenge_id, code.strip())):
            raise ValueError("Code incorrect")
        _challenges.pop(challenge_id, None)
        return {**ch["payload"], "phone": ch["phone"]}
