"""Étape 3 : droits de page côté serveur, sessions, mots de passe, ordres du cloud, second facteur, sauvegardes, HTTPS local."""
import io
import os
import ssl
import uuid

import pytest
from conftest import SUPER, Session
from sqlalchemy import text


def sql(statement, **params):
    from database.config import db_manager
    with db_manager.get_master_session() as s:
        r = s.execute(text(statement), params)
        return r.fetchall() if r.returns_rows else None


@pytest.fixture
def user(client, shop):
    """Fabrique un compte du commerce ; le cloud n'ouvrant qu'aux administrateurs, le rôle voulu est posé après la connexion."""
    slug, admin = shop

    def make(role="caissier", permissions=None, phone=None):
        email, password = f"u{uuid.uuid4().hex[:8]}@{slug}.gn", uuid.uuid4().hex
        r = admin("POST", "/users", json={"email": email, "password": password, "first_name": "U", "last_name": "T", "phone": phone,
                                          "employee_code": uuid.uuid4().hex[:8], "role": "admin", "tenant_id": slug, "permissions": permissions})
        assert r.status_code == 200, r.text
        s = Session(client, email, password)
        s.email, s.password, s.id, s.slug = email, password, r.json()["id"], slug
        s.role = lambda name: sql(f"UPDATE t_{slug}.users SET role=CAST(:r AS t_{slug}.userrole) WHERE id=:i" if _enum_in(slug)
                                  else f"UPDATE t_{slug}.users SET role=:r WHERE id=:i", r={"admin": "ADMIN", "pharmacien": "PHARMACIST", "caissier": "CASHIER"}[name], i=s.id)
        if role != "admin":
            s.role(role)
        return s
    return make


def _enum_in(slug):
    return bool(sql("SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname=:n AND t.typname='userrole'", n=f"t_{slug}"))


# ---------- 13 : droits de page ----------
def test_chaque_adresse_a_une_regle(client):
    from server import app
    from services.page_access import rule_for
    # Hors de cette liste, toute adresse protégée par une session doit être déclarée dans page_access.RULES
    without_session = ("/api/platform", "/api/public", "/api/cloud-sync/{slug}", "/api/setup/status", "/api/health", "/api/version")
    missing, seen = [], 0
    for path, verbs in app.openapi()["paths"].items():
        if not path.startswith("/api/") or path.startswith(without_session):
            continue
        for verb in verbs:
            seen += 1
            try:
                rule_for(verb.upper(), path)
            except LookupError:
                missing.append(f"{verb.upper()} {path}")
    assert seen > 200 and not missing, missing


def test_memes_pages_que_l_ecran():
    import re
    from services import page_access
    path = os.path.join(os.path.dirname(__file__), "../../frontend/src/config/pagesAccess.js")
    if not os.path.exists(path):
        pytest.skip("interface absente")
    source = open(path, encoding="utf-8").read()
    assert set(re.findall(r"key: '(/[a-z-]+)'", source)) == page_access.ALL_PAGES
    for role in ("pharmacien", "caissier"):
        block = re.search(role + r": \[(.*?)\]", source, re.S).group(1)
        assert set(re.findall(r"'(/[a-z-]+)'", block)) == page_access.ROLE_DEFAULTS[role]


HIDDEN = ["/suppliers", "/debts", "/debts/dashboard", "/supplies", "/reports/dashboard", "/reports/sales", "/supplier-debts", "/stock-lots",
          "/insurance/members", "/insurance/summary", "/inventory/sessions/history", "/stock/movements", "/users", "/shifts/history",
          "/discounts/rules", "/prices/history", "/stock/losses/history"]


def test_caissier_limite_aux_ventes(user):
    cashier = user("caissier", ["/sales"])
    for path in HIDDEN:
        r = cashier("GET", path)
        assert r.status_code == 403 and r.json()["detail"].startswith("Accès refusé"), (path, r.status_code, r.text[:100])
    for path in ("/products", "/customers", "/sales", "/pending-sales", "/payment-methods", "/settings", "/shifts/current", "/categories",
                 "/stock-lots/sellable", "/returns", "/auth/me", "/subscription/status"):
        assert cashier("GET", path).status_code == 200, path


def test_defauts_du_role_et_changement_immediat(shop, user):
    cashier = user("caissier")
    for path in ("/reports/dashboard", "/supplies", "/customers", "/stock/losses/history", "/insurance/members", "/suppliers"):
        assert cashier("GET", path).status_code == 200, path
    for path in ("/debts", "/users", "/reports/sales", "/shifts/history", "/supplier-debts"):
        assert cashier("GET", path).status_code == 403, path
    r = shop[1]("PUT", f"/users/{cashier.id}", json={"permissions": ["/customers"]})
    assert r.status_code == 200, r.text
    assert cashier("GET", "/supplies").status_code == 403
    assert cashier("GET", "/customers").status_code == 200


def test_page_cochee_hors_du_role_reste_fermee(user):
    cashier = user("caissier", ["/sales", "/debts", "/users", "/settings"])
    assert cashier("GET", "/debts").status_code == 403
    assert cashier("GET", "/users").status_code == 403


def test_pharmacien_et_admin(shop, user):
    pharmacist = user("pharmacien")
    for path in ("/products", "/suppliers", "/reports/sales", "/stock/movements"):
        assert pharmacist("GET", path).status_code == 200, path
    assert pharmacist("GET", "/debts").status_code == 403
    for path in HIDDEN:
        assert shop[1]("GET", path).status_code == 200, path


def test_sans_caisse_ouverte_les_actions_sont_refusees(shop, user):
    from datetime import timedelta
    from services.tz_service import now_local
    slug, admin = shop
    today = now_local().date()

    def plan(who, day, start, end):
        r = admin("POST", "/shift-schedules", json={"user_id": who.id, "scheduled_date": day.isoformat(), "start_time": start, "end_time": end})
        assert r.status_code == 200, r.text

    assert admin("POST", "/products", json={"name": "Doliprane", "price": 1000, "purchase_price": 500}).status_code == 200
    person = user("pharmacien", ["/dashboard", "/inventory", "/products", "/customers", "/sales"])
    refused = person("POST", "/inventory/sessions", json={})
    assert refused.status_code == 403 and refused.json()["detail"].startswith("Accès restreint : Vous n'êtes pas planifié"), refused.text
    plan(person, today - timedelta(days=1), "00:00", "23:59")  # planifié hier seulement
    assert person("POST", "/inventory/sessions", json={}).status_code == 403
    # Restent ouverts : tableau de bord, lecture, file hors ligne, caisse
    assert person("GET", "/reports/dashboard").status_code == 200
    assert "Accès restreint" not in person("POST", "/products", json={}).text
    assert "Accès restreint" not in person("PUT", f"/customers/{uuid.uuid4()}", json={}).text
    assert person("GET", "/shift-schedules/check-eligibility").json()["is_eligible"] is False

    # Caisse ouverte : accès rendu ; caisse clôturée : refusé de nouveau
    assert person("POST", "/shifts/open", json={"opening_amount": 0}).status_code == 200
    r = person("POST", "/inventory/sessions", json={})
    assert r.status_code == 200, r.text
    assert person("POST", "/shifts/close", json={"actual_closing_amount": 0}).status_code == 200
    assert person("POST", f"/inventory/sessions/{r.json()['id']}/refresh-theoretical").status_code == 403

    # Planifié maintenant : il peut ouvrir sa caisse, et doit le faire ; l'administrateur n'est jamais concerné
    plan(person, today, "00:00", "23:59")
    seen = person("GET", "/shift-schedules/check-eligibility").json()
    assert seen["is_eligible"] is True and seen["suggested_end_time"] == "23:59", seen
    refused = person("POST", f"/inventory/sessions/{r.json()['id']}/refresh-theoretical")
    assert refused.status_code == 403 and "Ouvrez votre caisse" in refused.json()["detail"], refused.text
    assert person("POST", "/shifts/open", json={"opening_amount": 0}).status_code == 200
    assert person("POST", f"/inventory/sessions/{r.json()['id']}/refresh-theoretical").status_code == 200
    # En shift, mais page non accordée par l'administrateur : refusé
    assert person("GET", "/supplies").json()["detail"].startswith("Accès refusé")
    assert admin("DELETE", f"/inventory/sessions/{r.json()['id']}").status_code == 200


# ---------- 14 à 17 : sessions, mots de passe, ordres, route retirée ----------
def test_jeton_appareil_de_confiance_n_ouvre_pas_de_session(client, user):
    from services import two_factor
    admin = user("admin")
    token = two_factor.issue_device_token(admin.id, "+224620000001")
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert two_factor.device_trusted(token, admin.id, "620000001")


def test_changer_son_mot_de_passe_ferme_les_autres_sessions(client, user):
    import time
    first = user("admin")
    other = Session(client, first.email, first.password)
    time.sleep(1.1)      # les jetons sont datés à la seconde
    short = first("PUT", "/auth/change-password", json={"current_password": first.password, "new_password": "court12"})
    assert short.status_code == 400 and "8 caractères" in short.json()["detail"]
    r = first("PUT", "/auth/change-password", json={"current_password": first.password, "new_password": "nouveau-mot-de-passe"})
    assert r.status_code == 200, r.text
    assert other("GET", "/auth/me").status_code == 401
    assert first("GET", "/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200
    assert Session(client, first.email, "nouveau-mot-de-passe")("GET", "/auth/me").status_code == 200


def test_super_admin_et_reinitialisation(client, platform, user):
    import time
    admin = user("admin")
    time.sleep(1.1)
    path = f"/platform/pharmacies/{admin.slug}/reset-admin-password"
    assert platform("POST", path, json={"email": admin.email, "new_password": "court12"}).status_code == 400
    r = platform("POST", path, json={"email": admin.email, "new_password": "remis-a-neuf", "phone": "620112233"})
    assert r.status_code == 200, r.text
    assert admin("GET", "/auth/me").status_code == 401
    assert Session(client, admin.email, "remis-a-neuf")("GET", "/auth/me").json()["phone"] == "620112233"
    # Mot de passe du super admin : remis à l'identique, la session du test continue avec le nouveau jeton
    other = Session(client, *SUPER)
    time.sleep(1.1)
    r = platform("POST", "/platform/change-password", json={"current_password": SUPER[1], "new_password": SUPER[1]})
    assert r.status_code == 200, r.text
    platform.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert platform("GET", "/platform/pharmacies").status_code == 200
    assert other("GET", "/platform/pharmacies").status_code == 401


def test_nouveaux_comptes_huit_caracteres(shop):
    slug, admin = shop
    body = {"email": f"c@{slug}.gn", "password": "court12", "first_name": "a", "last_name": "b", "employee_code": "Z1", "role": "caissier", "tenant_id": slug}
    assert admin("POST", "/users", json=body).status_code == 400
    assert admin("POST", "/auth/register", json=body).status_code == 400


@pytest.fixture
def relay(monkeypatch):
    """Commerce relié à un serveur local : les ordres transmis sont notés au lieu d'attendre ce serveur."""
    from services import remote_commands as rc
    import database.directory as directory
    import auth
    sent = []
    monkeypatch.setattr(rc, "enqueue", lambda slug, method, path, *a, **k: sent.append((slug, method, path)) or "cmd")
    monkeypatch.setattr(rc, "wait_result", lambda *a, **k: {"code": 200, "body": "{}"})
    monkeypatch.setattr(directory, "is_mirror_tenant", lambda slug: True)
    monkeypatch.setattr(auth, "is_mirror_tenant", lambda slug: True)
    return sent


ORDER = ("POST", "/prices/update")


def test_ordre_transmis_seulement_par_un_admin_en_session(user, request):
    admin = user("admin")      # créé avant de relier le commerce
    relay = request.getfixturevalue("relay")
    from services import remote_commands as rc
    assert rc.is_relayable("POST", "/api" + ORDER[1]), "adresse d'essai non transmissible"
    assert admin(*ORDER, json={}).status_code == 200 and len(relay) == 1

    assert admin("POST", "/auth/logout").status_code == 200
    assert admin(*ORDER, json={}).status_code == 401 and len(relay) == 1


@pytest.mark.parametrize("change,code", [("is_active=false", 423), ("role", 423), ("permissions", 423)])
def test_ordre_refuse_si_le_compte_a_change(user, request, change, code):
    admin = user("admin")
    sent = request.getfixturevalue("relay")
    if change == "role":
        admin.role("caissier")
    elif change == "permissions":
        sql(f"UPDATE t_{admin.slug}.users SET permissions='[\"/sales\"]' WHERE id=:i", i=admin.id)
    else:
        sql(f"UPDATE t_{admin.slug}.users SET {change} WHERE id=:i", i=admin.id)
    assert admin(*ORDER, json={}).status_code == code
    assert sent == []


def test_ancienne_synchro_retiree(shop):
    for method, path in (("POST", "/sync/push"), ("GET", "/sync/pull"), ("GET", "/sync/status")):
        assert shop[1](method, path, json={"changes": []}).status_code == 404


# ---------- 18 : code SMS ----------
@pytest.fixture
def sms(monkeypatch):
    from services import local_settings, two_factor
    codes = []
    real = local_settings.get
    values = {"TWO_FACTOR_ENABLED": "1", "SUPER_ADMIN_PHONE": "+224620999999"}
    monkeypatch.setattr(local_settings, "get", lambda key, default="": values.get(key) or real(key, default))
    monkeypatch.setattr(two_factor, "_deliver", lambda phone, code: codes.append(code))
    monkeypatch.setattr(two_factor, "RESEND_COOLDOWN", 0)
    return codes


def login(client, u):
    return client.post("/api/auth/login", json={"email": u.email, "password": u.password})


def wrong(code):
    return f"{(int(code) + 1) % 1000000:06d}"


def test_admin_sans_telephone_refuse(client, user, request):
    admin = user("admin")
    request.getfixturevalue("sms")
    r = login(client, admin)
    assert r.status_code == 403 and "téléphone" in r.json()["detail"]
    assert admin("PUT", f"/users/{admin.id}", json={"phone": "12"}).status_code == 400
    assert admin("PUT", f"/users/{admin.id}", json={"phone": "620445566"}).status_code == 200
    assert login(client, admin).json()["two_factor_required"] is True


def test_redemander_un_code_ne_remet_pas_les_essais_a_zero(client, user, request):
    admin = user("admin", phone=f"62{uuid.uuid4().int % 10**7:07d}")
    codes = request.getfixturevalue("sms")
    cid = login(client, admin).json()["challenge_id"]
    verify = lambda code: client.post("/api/auth/2fa/verify", json={"challenge_id": cid, "code": code}).status_code
    resend = lambda: client.post("/api/auth/2fa/resend", json={"challenge_id": cid}).status_code
    for _ in range(3):
        assert verify(wrong(codes[-1])) == 401
    assert resend() == 200
    for _ in range(2):
        assert verify(wrong(codes[-1])) == 401
    assert resend() == 429
    assert verify(codes[-1]) == 429


def test_nombre_de_renvois_et_bon_code(client, user, request):
    admin = user("admin", phone=f"62{uuid.uuid4().int % 10**7:07d}")
    codes = request.getfixturevalue("sms")
    cid = login(client, admin).json()["challenge_id"]
    results = [client.post("/api/auth/2fa/resend", json={"challenge_id": cid}).status_code for _ in range(4)]
    assert results == [200, 200, 200, 429]
    r = client.post("/api/auth/2fa/verify", json={"challenge_id": cid, "code": codes[-1]})
    assert r.status_code == 200 and r.json()["access_token"]


def test_recommencer_la_connexion_ne_donne_pas_d_essais_illimites(client, user, request):
    admin = user("admin", phone=f"62{uuid.uuid4().int % 10**7:07d}")
    codes = request.getfixturevalue("sms")
    errors = 0
    for _ in range(6):
        r = login(client, admin)
        if r.status_code == 429:
            break
        for _ in range(4):
            errors += client.post("/api/auth/2fa/verify", json={"challenge_id": r.json()["challenge_id"], "code": wrong(codes[-1])}).status_code == 401
    assert errors == 10 and login(client, admin).status_code == 429


# ---------- 19 : HTTPS local ----------
def test_certificat_local(tmp_path, monkeypatch):
    from cryptography import x509
    from services import local_https
    monkeypatch.setattr(local_https, "CERT_DIR", tmp_path / "certs")
    monkeypatch.setattr(local_https, "CA_DIR", tmp_path / "ca")
    assert local_https.ensure("")["state"] == "absent"
    assert local_https.ensure("PC-Caisse,192.168.1.20,8.8.8.8,bad_name!")["state"] == "new_ca"
    ca = (tmp_path / "certs/ca.crt").read_bytes()
    cert = x509.load_pem_x509_certificate((tmp_path / "certs/serveur.crt").read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert san.get_values_for_type(x509.DNSName) == ["localhost", "pc-caisse", "pc-caisse.local"]
    assert [str(i) for i in san.get_values_for_type(x509.IPAddress)] == ["127.0.0.1", "192.168.1.20"]
    assert local_https.ensure("")["state"] == "ok"
    assert local_https.ensure("pc-caisse,192.168.1.55")["state"] == "renewed"        # nouvelle IP : les postes n'ont rien à refaire
    assert (tmp_path / "certs/ca.crt").read_bytes() == ca
    assert not (tmp_path / "certs/ca.key").exists()
    assert (tmp_path / "ca/ca.key").stat().st_mode & 0o077 == 0
    assert _handshake(tmp_path, "pc-caisse") and _handshake(tmp_path, "192.168.1.55")
    with pytest.raises(ssl.SSLCertVerificationError):
        _handshake(tmp_path, "192.168.1.20")
    assert local_https.ensure("autre-pc,192.168.1.55")["state"] == "new_ca"


def _handshake(folder, host):
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(folder / "certs/serveur.crt", folder / "certs/serveur.key")
    browser = ssl.create_default_context(cafile=folder / "certs/ca.crt")
    a, b = ssl.MemoryBIO(), ssl.MemoryBIO()
    c, s = browser.wrap_bio(a, b, server_hostname=host), server.wrap_bio(b, a, server_side=True)
    done = set()
    for _ in range(10):
        for side in (c, s):
            try:
                side.do_handshake()
                done.add(side)
            except ssl.SSLWantReadError:
                pass
    return len(done) == 2


# ---------- 21 : sauvegardes ----------
@pytest.mark.parametrize("size", [0, 10, 1024 * 1024, 2 * 1024 * 1024 + 7])
def test_chiffrement_aller_retour(size):
    from services import backup_crypto as bc
    data, key = os.urandom(size), bc.new_recovery_key()
    out = io.BytesIO()
    assert bc.encrypt_stream(io.BytesIO(data), out, key, "cle-maitre") == size
    sealed = out.getvalue()
    assert b"".join(bc.decrypt_stream(io.BytesIO(sealed), "cle-maitre")) == data
    assert b"".join(bc.decrypt_stream(io.BytesIO(sealed), "autre-pc", lambda: key.lower().replace("-", " "))) == data
    with pytest.raises(bc.BackupKeyError):
        list(bc.decrypt_stream(io.BytesIO(sealed), "autre-pc", bc.new_recovery_key))
    if size > 1024 * 1024:
        for broken in (sealed[:-5], sealed[:1024 * 1024 + 600], sealed[:-1] + bytes([sealed[-1] ^ 1])):
            with pytest.raises(bc.BackupCorrupted):
                list(bc.decrypt_stream(io.BytesIO(broken), "cle-maitre"))


@pytest.fixture
def local_server(tmp_path, monkeypatch):
    from services import local_backup, secret_box
    monkeypatch.setenv("LOCAL_MASTER_KEY", "cle-maitre-de-test")
    monkeypatch.setattr(secret_box, "_loaded", False)
    monkeypatch.setattr(local_backup, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(local_backup, "enabled", lambda: True)
    yield tmp_path
    sql("DELETE FROM public.local_settings WHERE key LIKE 'BACKUP_%'")
    from services import local_settings
    local_settings.refresh()
    secret_box._loaded = False


TECHNICAL_VIEWS = [("GET", "/setup/local-config"), ("GET", "/setup/backup/status"), ("GET", "/cloud-sync/local/status")]
TECHNICAL = [("PUT", "/setup/local-config"), ("PUT", "/setup/local-commerce"), ("POST", "/setup/backup/run"),
             ("POST", "/setup/backup/recovery-key"), ("POST", "/setup/backup/recovery-key/confirm"), ("POST", "/cloud-sync/local/run")]


def test_reglages_techniques_modifiables_par_le_super_admin_seul(client, platform, user):
    bodies = {"/setup/local-commerce": {"cloud_url": "https://exemple.gn", "slug": "test", "tenant_schema": "t_test"},
              "/setup/backup/recovery-key": {"password": "x"}, "/setup/backup/recovery-key/confirm": {"last_group": "0000"}}
    for role in ("admin", "pharmacien", "caissier"):
        account = user(role)
        for method, path in TECHNICAL:
            assert account(method, path, json=bodies.get(path, {})).status_code == 403, (role, method, path)
        for method, path in TECHNICAL_VIEWS:
            assert account(method, path).status_code == (200 if role == "admin" else 403), (role, path)
    for method, path in TECHNICAL:      # hors serveur local : réponse normale de la route, jamais un refus d'accès
        assert platform(method, path, json=bodies.get(path, {})).status_code == 400, (method, path)
        assert client.request(method, f"/api{path}", json=bodies.get(path, {})).status_code in (401, 403)
    for method, path in TECHNICAL_VIEWS:
        assert platform(method, path).status_code == 200, path
    for path in ("/sales", "/products", "/users", "/stock/valuation", "/settings/agencies"):
        assert platform("GET", path).status_code == 403, path


def test_methode_de_valorisation_reservee_au_super_admin(shop, platform, monkeypatch):
    slug, admin = shop
    before = admin("GET", "/settings").json()["stock_valuation_method"]
    other = "lifo" if before != "lifo" else "fifo"
    r = admin("PUT", "/settings", json={"stock_valuation_method": other, "low_stock_threshold": 7})
    assert r.status_code == 403 and "super-admin" in r.json()["detail"]
    assert admin("GET", "/settings").json()["low_stock_threshold"] != 7
    # Le reste s'enregistre, avec ou sans la méthode inchangée
    assert admin("PUT", "/settings", json={"stock_valuation_method": before, "low_stock_threshold": 7}).status_code == 200
    assert admin("PUT", "/settings", json={"low_stock_threshold": 8}).json()["low_stock_threshold"] == 8
    assert platform("PUT", "/settings", json={"stock_valuation_method": other}).status_code == 403     # commerce non précisé
    assert platform("GET", "/settings?commerce=inconnu").status_code == 404
    assert platform("PUT", f"/settings?commerce={slug}", json={"stock_valuation_method": other}).status_code == 200
    assert admin("GET", "/settings").json()["stock_valuation_method"] == other
    assert platform("GET", f"/settings?commerce={slug}").json()["low_stock_threshold"] == 8
    import database.directory as directory
    monkeypatch.setattr(directory, "is_mirror_tenant", lambda s: True)
    assert platform("PUT", f"/settings?commerce={slug}", json={"stock_valuation_method": before}).status_code == 423


def test_double_authentification_exige_le_telephone_du_super_admin(platform, monkeypatch):
    from routes import setup
    from services import local_settings
    monkeypatch.setattr(setup, "is_local_server", lambda: True)
    keys = "('TWO_FACTOR_ENABLED', 'SUPER_ADMIN_PHONE')"
    try:
        r = platform("PUT", "/setup/local-config", json={"two_factor_enabled": True, "super_admin_phone": ""})
        assert r.status_code == 400 and "téléphone" in r.json()["detail"]
        r = platform("PUT", "/setup/local-config", json={"two_factor_enabled": False, "super_admin_phone": "+224620000000"})
        assert r.status_code == 200 and r.json()["super_admin_phone"] == "+224620000000"
    finally:
        sql(f"DELETE FROM public.local_settings WHERE key IN {keys}")
        local_settings.refresh()


def test_sauvegarde_chiffree_puis_restauree(platform, user, local_server, monkeypatch):
    import subprocess
    from services import local_backup
    admin = user("admin")
    # Tant que la clé n'est pas notée : sauvegarde lisible, comme avant
    r = platform("POST", "/setup/backup/run")
    assert r.status_code == 200 and r.json()["file"].endswith(".dump") and r.json()["encrypted"] is False
    assert platform("POST", "/setup/backup/recovery-key", json={"password": "faux"}).status_code == 400
    key = platform("POST", "/setup/backup/recovery-key", json={"password": SUPER[1]}).json()["key"]
    assert sql("SELECT value FROM public.local_settings WHERE key='BACKUP_RECOVERY_KEY'")[0][0].startswith("enc:v1:")
    assert platform("POST", "/setup/backup/recovery-key/confirm", json={"last_group": "0000"}).status_code == 400
    assert platform("POST", "/setup/backup/recovery-key/confirm", json={"last_group": key[-4:].lower()}).json()["encrypted"] is True
    r = platform("POST", "/setup/backup/run").json()
    path = local_server / r["file"]
    assert r["encrypted"] and path.name.endswith(".dump.enc") and b"PGDMP" not in path.read_bytes()
    assert not list(local_server.glob("*.part"))
    assert {b["encrypted"] for b in local_backup.list_backups()} == {True, False}

    # Restauration sur un autre PC (autre clé maître), avec la clé de récupération, dans une base vide
    url = os.environ["DATABASE_URL"]
    base, name = url.rsplit("/", 1)
    target = f"{name}_restore"
    from sqlalchemy import create_engine
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{target}"'))
        c.execute(text(f'CREATE DATABASE "{target}"'))
    try:
        script = os.path.join(os.path.dirname(__file__), "..", "scripts", "sauvegarde.py")
        env = {**os.environ, "DATABASE_URL": f"{base}/{target}", "LOCAL_MASTER_KEY": "un-autre-pc"}
        import sys
        run = lambda typed: subprocess.run([sys.executable, script, "restaurer", str(path)], env=env, input=typed, capture_output=True, text=True)
        refused = run("AAAA-BBBB\n")
        assert refused.returncode == 4 and "n'a pas été modifiée" in refused.stdout, refused.stdout + refused.stderr
        ok = run(key + "\n")
        assert ok.returncode == 0, ok.stdout + ok.stderr
        other = create_engine(f"{base}/{target}")
        with other.connect() as c:
            assert c.execute(text(f"SELECT count(*) FROM t_{admin.slug}.users WHERE email=:e"), {"e": admin.email}).scalar() == 1
        other.dispose()
    finally:
        with engine.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{target}" WITH (FORCE)'))
        engine.dispose()


def test_etat_de_la_copie(local_server):
    from services import local_backup
    assert local_backup.copy_status()["configured"] is False
    (local_server / "copie-etat.json").write_text('\ufeff{"derniere_reussite": "2020-01-01T00:00:00+00:00", "erreur": "Support absent"}', encoding="utf-8")
    st = local_backup.copy_status()
    assert st["configured"] and st["stale"] and st["error"] == "Support absent"
