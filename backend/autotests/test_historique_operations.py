"""Historique des opérations envoyées au serveur local : effacé 24 h après leur fin, sans perdre celles qui restent à faire."""
import uuid

import pytest
from sqlalchemy import text

from services import remote_commands as rc


def sql(query, **params):
    from database.config import db_manager
    with db_manager.schema_engine("public").begin() as conn:
        result = conn.execute(text(query), params)
        return result.fetchall() if result.returns_rows else None


@pytest.fixture
def slug(client):
    return f"hist{uuid.uuid4().hex[:8]}"


def add(slug, status, created, claimed=None, executed=None):
    """Opération dont les dates sont données en heures avant maintenant."""
    cmd = str(uuid.uuid4())
    ago = lambda h: "NULL" if h is None else f"now() - interval '{h} hours'"
    sql(f"INSERT INTO public.remote_commands (id, tenant_slug, method, path, query, body, content_type, \"user\", status, created_at, updated_at, claimed_at, executed_at) "
        f"VALUES (:i, :s, 'POST', '/api/shifts/open', '', '', '', '{{}}', :st, {ago(created)}, now(), {ago(claimed)}, {ago(executed)})",
        i=cmd, s=slug, st=status)
    return cmd


def remaining(slug):
    return {str(r[0]) for r in sql("SELECT id FROM public.remote_commands WHERE tenant_slug = :s", s=slug)}


def test_operations_terminees_effacees_apres_24h(slug):
    add(slug, "done", 25, 25, 25)
    add(slug, "failed", 25, 25, 25)
    recent = {add(slug, "done", 23, 23, 23), add(slug, "failed", 23, 23, 23)}
    rc.purge_history()
    assert remaining(slug) == recent


def test_operations_en_attente_ou_en_cours_gardees(slug):
    waiting = add(slug, "pending", 240)
    running = add(slug, "running", 240, 0)
    rc.purge_history()
    assert remaining(slug) == {waiting, running}
    assert [c["id"] for c in rc.claim(slug, 0)] == [waiting]


def test_delai_compte_depuis_l_application(slug):
    """Restée 10 jours en attente puis appliquée il y a 1 h : encore visible."""
    cmd = add(slug, "done", 240, 1, 1)
    rc.purge_history()
    assert remaining(slug) == {cmd}


def test_resultat_inconnu_reste_visible_24h(slug):
    """Le serveur local revient après plusieurs jours : l'échec est signalé avant d'être effacé."""
    cmd = add(slug, "running", 72, 72)
    assert rc.claim(slug, 0) == []
    rc.purge_history()
    assert [(c["id"], c["status"]) for c in rc.list_recent(slug)] == [(cmd, "failed")]


def test_operation_effacee_jamais_renvoyee(slug):
    cmd = add(slug, "done", 25, 25, 25)
    rc.purge_history()
    rc.set_result(slug, cmd, 200, "{}")   # réponse tardive : ne recrée rien
    rc.set_synced(slug, cmd)
    assert rc.claim(slug, 0) == [] and remaining(slug) == set()
