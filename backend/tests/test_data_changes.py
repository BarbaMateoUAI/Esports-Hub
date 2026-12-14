"""Trazabilidad de contratos y ofertas: permisos del endpoint, armado de diferencias y usuario de la sesión."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.main import app
from app.services import change_tracking
from app.services.change_tracking import action_label, bind_audit_user, field_changes


class _NoDB:
    def __getattr__(self, name):
        raise AssertionError(f"No debería accederse a la base de datos (db.{name})")


async def _no_db():
    yield _NoDB()


@pytest.fixture
def client():
    app.dependency_overrides[deps.get_db] = _no_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _as(user):
    async def _override():
        return user
    app.dependency_overrides[deps.get_current_user] = _override


# --- Permisos -------------------------------------------------------------------------

def test_guest_cannot_read_changes(client):
    assert client.get("/api/admin/audit/changes").status_code == 401


@pytest.mark.parametrize("roles,perms", [
    (["ProPlayer"], []),
    (["TeamOwner"], ["send_contracts", "accept_contracts"]),
    (["MatchAdmin"], ["manage_matches", "manage_users"]),
])
def test_users_without_view_audit_get_403(client, user_factory, roles, perms):
    _as(user_factory(roles=roles, permissions=perms))
    response = client.get("/api/admin/audit/changes")
    assert response.status_code == 403
    assert "view_audit" in response.json()["detail"]


def test_invalid_date_range_is_rejected_before_querying(client, user_factory):
    _as(user_factory(roles=["Admin"]))
    response = client.get("/api/admin/audit/changes?date_from=2026-12-10&date_to=2026-12-01")
    assert response.status_code == 400


@pytest.mark.parametrize("query", ["table_name=users", "operation=TRUNCATE", "record_id=0", "page_size=500"])
def test_invalid_filters_return_422(client, user_factory, query):
    _as(user_factory(permissions=["view_audit"]))
    assert client.get(f"/api/admin/audit/changes?{query}").status_code == 422


# --- Acción y diferencias -------------------------------------------------------------

@pytest.mark.parametrize("operation,old,new,expected", [
    ("SNAPSHOT", None, {"id": 1}, "Estado inicial"),
    ("INSERT", None, {"id": 1}, "Alta"),
    ("DELETE", {"id": 1}, None, "Eliminación definitiva"),
    ("UPDATE", {"is_deleted": False}, {"is_deleted": True}, "Baja lógica"),
    ("UPDATE", {"is_deleted": True}, {"is_deleted": False}, "Recuperación"),
    ("UPDATE", {"salary": 1, "is_deleted": False}, {"salary": 2, "is_deleted": False}, "Modificación"),
])
def test_action_label(operation, old, new, expected):
    assert action_label(operation, old, new) == expected


def test_update_lists_only_changed_fields_with_original_and_new_values():
    old = {"id": 7, "salary": 5000.0, "status": "PENDING", "duration_months": 12}
    new = {"id": 7, "salary": 6500.0, "status": "ACTIVE", "duration_months": 12}
    changes = field_changes("UPDATE", old, new, ["salary", "status"])
    assert changes == [
        {"field": "status", "old": "PENDING", "new": "ACTIVE"},
        {"field": "salary", "old": 5000.0, "new": 6500.0},
    ]


def test_insert_lists_registered_values_without_id():
    changes = field_changes("INSERT", None, {"id": 3, "salary": 100.0, "team_id": 2}, None)
    assert {c["field"] for c in changes} == {"salary", "team_id"}
    assert all(c["old"] is None for c in changes)


def test_snapshot_lists_the_state_when_traceability_started():
    changes = field_changes("SNAPSHOT", None, {"id": 3, "salary": 100.0, "status": "ACTIVE"}, ["id", "salary", "status"])
    assert changes == [
        {"field": "status", "old": None, "new": "ACTIVE"},
        {"field": "salary", "old": None, "new": 100.0},
    ]


def test_delete_lists_original_values():
    changes = field_changes("DELETE", {"id": 3, "salary": 100.0, "status": "ACTIVE"}, None, None)
    assert changes == [
        {"field": "status", "old": "ACTIVE", "new": None},
        {"field": "salary", "old": 100.0, "new": None},
    ]


# --- Usuario informado a la base --------------------------------------------------------

class _FakeSession:
    def __init__(self, in_tx):
        self.info, self._in_tx, self.executed = {}, in_tx, []

    def in_transaction(self):
        return self._in_tx

    async def execute(self, stmt, params=None):
        self.executed.append((str(stmt), params))


@pytest.mark.parametrize("in_tx,expected_calls", [(True, 1), (False, 0)])
def test_bind_audit_user_sets_session_variables(in_tx, expected_calls):
    db = _FakeSession(in_tx)
    asyncio.run(bind_audit_user(db, 42, "admin@ehb.com"))
    assert db.info[change_tracking.AUDIT_USER_KEY] == (42, "admin@ehb.com")
    assert len(db.executed) == expected_calls
    if expected_calls:
        sql, params = db.executed[0]
        assert "app.user_id" in sql and "app.user_email" in sql
        assert params == {"user_id": "42", "email": "admin@ehb.com"}


def test_new_transactions_reapply_the_user():
    """after_begin vuelve a fijar el usuario en cada transacción nueva de la sesión."""
    calls = []

    class _Conn:
        def execute(self, stmt, params):
            calls.append(params)

    class _Sess:
        info = {change_tracking.AUDIT_USER_KEY: (5, "owner@ehb.com")}

    change_tracking._apply_audit_user(_Sess(), None, _Conn())
    assert calls == [{"user_id": "5", "email": "owner@ehb.com"}]

    calls.clear()
    _Sess.info = {}
    change_tracking._apply_audit_user(_Sess(), None, _Conn())
    assert calls == []  # sin usuario (tarea interna) no se fija nada
