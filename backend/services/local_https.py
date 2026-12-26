"""Certificat HTTPS du serveur local : une autorité propre au commerce signe le certificat du PC serveur.

- La clé de l'autorité reste dans CA_DIR (volume Docker lu par le seul backend), jamais sur les postes.
- L'autorité ne vaut que pour le nom de ce PC et les adresses de réseau privé (contraintes de noms) : installée sur un poste,
  elle ne permet pas d'imiter un site d'Internet.
- LAN_HOSTS (nom du PC et adresses IP, écrit dans le .env par preparer-https.ps1) donne les adresses couvertes. Vide = valeurs déjà connues.
Le certificat est refait si une adresse change ou s'il expire dans moins de 60 jours ; les postes n'ont rien à refaire
tant que le nom du PC ne change pas.
"""
import datetime as dt
import ipaddress
import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import List, Tuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

logger = logging.getLogger(__name__)

CERT_DIR = Path(os.environ.get("CERT_DIR") or "/certs")        # lu aussi par nginx
CA_DIR = Path(os.environ.get("CERT_CA_DIR") or "/certs-ca")    # clé de l'autorité : backend seulement
CA_DAYS, CERT_DAYS, RENEW_DAYS = 3650, 800, 60
PRIVATE_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]


def parse_hosts(raw: str) -> Tuple[List[str], List[str]]:
    """(noms, adresses IP privées) à partir d'une liste séparée par des virgules ou des espaces ; le reste est ignoré."""
    names, ips = [], []
    for item in re.split(r"[,;\s]+", (raw or "").strip().lower()):
        if not item:
            continue
        try:
            ip = ipaddress.ip_address(item)
            if ip.version == 4 and any(ip in n for n in PRIVATE_NETS) and str(ip) not in ips:
                ips.append(str(ip))
        except ValueError:
            if re.fullmatch(r"[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?", item) and item != "localhost" and item not in names:
                names.append(item)
    return names, ips


def _write(path: Path, data: bytes, mode: int):
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _pem(cert: x509.Certificate) -> bytes:
    return cert.public_bytes(serialization.Encoding.PEM)


def _key_pem(key) -> bytes:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def _dns(names: List[str]) -> List[str]:
    return ["localhost"] + [n for name in names for n in (name, f"{name}.local")]


def _new_ca(names: List[str]):
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    subject = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DynPharma - DynShop"),
                         x509.NameAttribute(NameOID.COMMON_NAME, f"DynPharma serveur {names[0]} {now:%Y-%m-%d}"[:64])])
    permitted = [x509.DNSName(n) for n in _dns(names)] + [x509.IPAddress(n) for n in PRIVATE_NETS]
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=CA_DAYS))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
            .add_extension(x509.NameConstraints(permitted_subtrees=permitted, excluded_subtrees=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    return key, cert


def _new_cert(ca_key, ca: x509.Certificate, names: List[str], ips: List[str]):
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    san = [x509.DNSName(n) for n in _dns(names)] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ["127.0.0.1"] + ips]
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])]))
            .issuer_name(ca.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(min(now + dt.timedelta(days=CERT_DAYS), ca.not_valid_after_utc))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    return key, cert


def ensure(lan_hosts: str = None) -> dict:
    """Crée ou renouvelle ce qui doit l'être. Retourne {state: absent|ok|renewed|new_ca, names, ips}."""
    state_file = CA_DIR / "etat.json"
    try:
        known = json.loads(state_file.read_text())
    except (OSError, ValueError):
        known = {}
    names, ips = parse_hosts(os.environ.get("LAN_HOSTS", "") if lan_hosts is None else lan_hosts)
    if not names:
        names, ips = known.get("names") or [], ips or known.get("ips") or []
    if not names:
        return {"state": "absent", "names": [], "ips": []}

    CERT_DIR.mkdir(parents=True, exist_ok=True)
    CA_DIR.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    soon = now + dt.timedelta(days=RENEW_DAYS)
    state, ca, ca_key = "ok", None, None
    try:
        ca = x509.load_pem_x509_certificate((CA_DIR / "ca.crt").read_bytes())
        ca_key = serialization.load_pem_private_key((CA_DIR / "ca.key").read_bytes(), None)
    except (OSError, ValueError):
        pass
    if ca is None or ca_key is None or set(names) - set(known.get("names") or []) or ca.not_valid_after_utc < soon:
        ca_key, ca = _new_ca(names)
        _write(CA_DIR / "ca.key", _key_pem(ca_key), 0o600)
        _write(CA_DIR / "ca.crt", _pem(ca), 0o644)
        state = "new_ca"
    try:
        current = x509.load_pem_x509_certificate((CERT_DIR / "serveur.crt").read_bytes())
        expires = current.not_valid_after_utc
        complete = (CERT_DIR / "serveur.key").exists() and (CERT_DIR / "ca.crt").read_bytes() == _pem(ca)
    except (OSError, ValueError):
        expires, complete = now, False
    if state == "new_ca" or not complete or expires < soon or known.get("names") != names or known.get("ips") != ips:
        key, cert = _new_cert(ca_key, ca, names, ips)
        _write(CERT_DIR / "serveur.key", _key_pem(key), 0o600)
        _write(CERT_DIR / "ca.crt", _pem(ca), 0o644)
        _write(CERT_DIR / "serveur.crt", _pem(cert), 0o644)     # en dernier : nginx surveille ce fichier
        _write(state_file, json.dumps({"names": names, "ips": ips}).encode(), 0o600)
        state = state if state == "new_ca" else "renewed"
    return {"state": state, "names": names, "ips": ips}


def start_renewal():
    """Vérifie l'échéance une fois par jour (le PC peut rester des mois sans relancer l'installation)."""
    if os.environ.get("LOCAL_SERVER") != "1":
        return

    def loop():
        while True:
            time.sleep(86400)
            try:
                if ensure()["state"] not in ("ok", "absent"):
                    logger.info("Certificat HTTPS local renouvelé")
            except Exception as e:
                logger.warning(f"Renouvellement du certificat HTTPS local : {e}")
    threading.Thread(target=loop, name="local-https", daemon=True).start()
