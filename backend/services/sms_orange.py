"""Envoi de SMS via l'API Orange (SMS Guinée) — OAuth2 client_credentials + cache du token."""
import os
import base64
import logging
import threading
import time
from urllib.parse import quote

import requests

logger = logging.getLogger(__name__)

TOKEN_URL = "https://api.orange.com/oauth/v3/token"
SMS_URL = "https://api.orange.com/smsmessaging/v1/outbound/{sender}/requests"

_token = {"value": None, "expires_at": 0.0}
_lock = threading.Lock()


class SmsError(Exception):
    pass


def _cfg():
    return (
        os.environ.get("ORANGE_SMS_CLIENT_ID", "").strip(),
        os.environ.get("ORANGE_SMS_CLIENT_SECRET", "").strip(),
        os.environ.get("ORANGE_SMS_SENDER", "tel:+2240000").strip() or "tel:+2240000",
    )


def is_configured() -> bool:
    cid, secret, _ = _cfg()
    return bool(cid and secret)


def normalize_phone(raw: str) -> str:
    """Numéro guinéen → E.164 (+224XXXXXXXXX). ValueError si invalide."""
    digits = "".join(c for c in (raw or "") if c.isdigit())
    if digits.startswith("00224"):
        digits = digits[2:]
    if len(digits) == 9:
        digits = "224" + digits
    if not (digits.startswith("224") and len(digits) == 12):
        raise ValueError("Numéro de téléphone guinéen invalide (attendu +224 XXX XX XX XX)")
    return "+" + digits


def _get_token() -> str:
    if _token["value"] and time.time() < _token["expires_at"]:
        return _token["value"]
    with _lock:
        if _token["value"] and time.time() < _token["expires_at"]:
            return _token["value"]
        cid, secret, _ = _cfg()
        basic = base64.b64encode(f"{cid}:{secret}".encode()).decode()
        r = requests.post(TOKEN_URL, headers={"Authorization": f"Basic {basic}", "Accept": "application/json"},
                          data={"grant_type": "client_credentials"}, timeout=10)
        if r.status_code != 200:
            logger.error(f"Orange OAuth: HTTP {r.status_code}")
            raise SmsError("Authentification Orange SMS impossible")
        body = r.json()
        _token["value"] = body["access_token"]
        _token["expires_at"] = time.time() + max(0, int(body.get("expires_in", 3600)) - 60)
        return _token["value"]


def send_sms(phone_e164: str, text: str) -> None:
    """Envoie un SMS ; SmsError en cas d'échec (le texte n'est jamais journalisé)."""
    if not is_configured():
        raise SmsError("Service SMS Orange non configuré (ORANGE_SMS_CLIENT_ID / ORANGE_SMS_CLIENT_SECRET)")
    _, _, sender = _cfg()
    payload = {"outboundSMSMessageRequest": {
        "address": f"tel:{phone_e164}",
        "senderAddress": sender,
        "outboundSMSTextMessage": {"message": text},
    }}
    for attempt in range(2):
        token = _get_token()
        r = requests.post(SMS_URL.format(sender=quote(sender, safe="")),
                          headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                          json=payload, timeout=15)
        if r.status_code == 401 and attempt == 0:
            _token.update(value=None, expires_at=0)
            continue
        if r.status_code >= 400:
            logger.error(f"Orange SMS: HTTP {r.status_code} vers {phone_e164[:7]}…")
            raise SmsError(f"Envoi du SMS refusé par Orange ({r.status_code})")
        return
    raise SmsError("Authentification Orange SMS expirée")
