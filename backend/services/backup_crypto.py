"""Chiffrement des sauvegardes de la base locale (AES-256-GCM, clé différente pour chaque fichier).

La clé du fichier y est enfermée deux fois : avec la clé de récupération, notée par l'administrateur (restauration sur
n'importe quel PC), et avec la clé maître du serveur (restauration sur ce PC sans rien saisir).
La clé maître, qui chiffre les réglages en base (jeton cloud, SMS), y est enfermée avec la clé de récupération : sur un
nouveau PC, ces réglages restent lisibles après la restauration.

Format : MAGIC, taille de l'en-tête (4 octets), en-tête JSON, puis des blocs [taille (4 octets) + données chiffrées].
Chaque bloc est lié à l'en-tête, à son rang et au fait d'être le dernier : un fichier modifié, coupé ou réordonné est refusé.
"""
import base64
import hashlib
import json
import re
import secrets
import struct
from datetime import datetime, timezone
from typing import BinaryIO, Callable, Iterator, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"DYNSAUV1"
SUFFIX = ".dump.enc"
CHUNK = 1024 * 1024


class BackupKeyError(Exception):
    """Aucune des clés disponibles n'ouvre ce fichier."""


class BackupCorrupted(Exception):
    """Fichier abîmé ou incomplet."""


def new_recovery_key() -> str:
    """160 bits en 8 groupes de 4 (lettres A-Z et chiffres 2-7 : ni 0 ni 1, donc pas de confusion en recopiant)."""
    raw = base64.b32encode(secrets.token_bytes(20)).decode()
    return "-".join(raw[i:i + 4] for i in range(0, 32, 4))


def normalize_key(key: str) -> str:
    return re.sub(r"[^A-Z2-7]", "", (key or "").upper())


def fingerprint(key: str) -> str:
    return hashlib.sha256(b"dynpharma-empreinte:" + normalize_key(key).encode()).hexdigest()[:16]


def _wrap_key(secret: str, purpose: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=f"dynpharma-sauvegarde-{purpose}".encode()).derive(secret.encode())


def _wrap(secret: str, purpose: str, data_key: bytes) -> str:
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(_wrap_key(secret, purpose)).encrypt(nonce, data_key, purpose.encode())).decode()


def _unwrap(secret: str, purpose: str, wrapped: str) -> Optional[bytes]:
    raw = base64.b64decode(wrapped)
    try:
        return AESGCM(_wrap_key(secret, purpose)).decrypt(raw[:12], raw[12:], purpose.encode())
    except InvalidTag:
        return None


def encrypt_stream(source: BinaryIO, target: BinaryIO, recovery_key: str, master_key: str = "") -> int:
    """Chiffre source vers target ; retourne le nombre d'octets lus."""
    data_key = secrets.token_bytes(32)
    keys = {"recuperation": _wrap(normalize_key(recovery_key), "recuperation", data_key)}
    if master_key:
        keys["serveur"] = _wrap(master_key, "serveur", data_key)
        keys["reglages"] = _wrap(normalize_key(recovery_key), "reglages", master_key.encode())
    header = json.dumps({"cree_le": datetime.now(timezone.utc).isoformat(), "cle": fingerprint(recovery_key), "cles": keys}).encode()
    target.write(MAGIC + struct.pack(">I", len(header)) + header)
    aes, bind = AESGCM(data_key), hashlib.sha256(header).digest()
    total, index = 0, 0
    block = _read(source, CHUNK)
    while True:
        following = _read(source, CHUNK) if block else b""
        last = not following
        sealed = aes.encrypt(struct.pack(">IQ", 0, index), block, bind + (b"F" if last else b"-"))
        target.write(struct.pack(">I", len(sealed)) + sealed)
        total += len(block)
        if last:
            return total
        block, index = following, index + 1


def _read(f: BinaryIO, size: int) -> bytes:
    """Lit exactement size octets, sauf en fin de flux (un tube peut rendre des morceaux plus petits)."""
    parts, missing = [], size
    while missing:
        part = f.read(missing)
        if not part:
            break
        parts.append(part)
        missing -= len(part)
    return b"".join(parts)


def _header(source: BinaryIO):
    if source.read(len(MAGIC)) != MAGIC:
        raise BackupCorrupted("Ce fichier n'est pas une sauvegarde chiffrée DynPharma")
    try:
        header = source.read(struct.unpack(">I", source.read(4))[0])
        return header, json.loads(header)["cles"]
    except (struct.error, ValueError, KeyError):
        raise BackupCorrupted("En-tête de sauvegarde illisible")


def original_master_key(source: BinaryIO, recovery_key: str) -> str:
    """Clé maître du serveur qui a fait la sauvegarde (vide si le fichier ne la contient pas : sauvegardes plus anciennes)."""
    keys = _header(source)[1]
    raw = _unwrap(normalize_key(recovery_key), "reglages", keys["reglages"]) if keys.get("reglages") else None
    return raw.decode() if raw else ""


def decrypt_stream(source: BinaryIO, master_key: str = "", ask_recovery_key: Callable[[], str] = None) -> Iterator[bytes]:
    """Rend le contenu bloc par bloc. La clé de récupération n'est demandée que si celle du serveur ne convient pas."""
    header, keys = _header(source)
    data_key = _unwrap(master_key, "serveur", keys["serveur"]) if master_key and keys.get("serveur") else None
    if data_key is None and ask_recovery_key:
        data_key = _unwrap(normalize_key(ask_recovery_key()), "recuperation", keys["recuperation"])
    if data_key is None:
        raise BackupKeyError("Clé de récupération incorrecte pour cette sauvegarde")
    aes, bind, index = AESGCM(data_key), hashlib.sha256(header).digest(), 0
    size = source.read(4)
    while True:
        if len(size) != 4:
            raise BackupCorrupted("Sauvegarde incomplète")
        length = struct.unpack(">I", size)[0]
        if length > CHUNK + 16:
            raise BackupCorrupted("Sauvegarde abîmée")
        sealed = source.read(length)
        size = source.read(4)
        last = not size
        try:
            yield aes.decrypt(struct.pack(">IQ", 0, index), sealed, bind + (b"F" if last else b"-"))
        except InvalidTag:
            raise BackupCorrupted("Sauvegarde abîmée ou incomplète")
        if last:
            return
        index += 1
