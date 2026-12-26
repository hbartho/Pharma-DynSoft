"""Chiffrement des paramètres sensibles stockés en base (installation locale).

La clé maître vient du fichier secret Docker MASTER_KEY_FILE (défaut /run/secrets/master_key) ou de LOCAL_MASTER_KEY.
Sans clé (cloud / preview), les valeurs restent en clair : elles proviennent de l'environnement géré par la plateforme.
"""
import base64
import hashlib
import os
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

PREFIX = "enc:v1:"
_fernet: Optional[Fernet] = None
_loaded = False


def _key_material() -> str:
    env = (os.environ.get("LOCAL_MASTER_KEY") or "").strip()
    if env:
        return env
    path = os.environ.get("MASTER_KEY_FILE") or "/run/secrets/master_key"
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _fernet_for(material: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(material.encode()).digest()))


def _get() -> Optional[Fernet]:
    global _fernet, _loaded
    if not _loaded:
        material = _key_material()
        _fernet = _fernet_for(material) if material else None
        _loaded = True
    return _fernet


def master_key() -> str:
    """Clé maître du serveur (vide sur le cloud)."""
    return _key_material()


def available() -> bool:
    return _get() is not None


def is_encrypted(value: Optional[str]) -> bool:
    return bool(value) and value.startswith(PREFIX)


def encrypt(value: str) -> str:
    f = _get()
    if f is None or not value or is_encrypted(value):
        return value
    return PREFIX + f.encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    if not is_encrypted(value):
        return value
    f = _get()
    if f is None:
        raise RuntimeError("clé de chiffrement locale absente (fichier secrets/master_key)")
    try:
        return f.decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        raise RuntimeError("clé de chiffrement locale invalide : les paramètres chiffrés en base sont illisibles")


def rewrap(value: str, former_master_key: str) -> Optional[str]:
    """Valeur chiffrée par un autre serveur, rechiffrée avec la clé de celui-ci. None si l'ancienne clé ne l'ouvre pas."""
    try:
        return encrypt(_fernet_for(former_master_key).decrypt(value[len(PREFIX):].encode()).decode())
    except InvalidToken:
        return None
