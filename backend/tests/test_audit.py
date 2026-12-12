"""Auditoría: solo Admin o 'view_audit' pueden consultarla; logout requiere sesión."""
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.api import deps
from app.main import app
from app.services.audit_service import client_ip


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


def test_guest_cannot_read_audit(client):
    assert client.get("/api/admin/audit").status_code == 401


@pytest.mark.parametrize("roles,perms", [
    (["ProPlayer"], []),
    (["TeamOwner"], []),
    (["MatchAdmin"], ["manage_matches", "manage_users", "view_all"]),  # otros permisos de admin no alcanzan
])
def test_users_without_view_audit_get_403(client, user_factory, roles, perms):
    _as(user_factory(roles=roles, permissions=perms))
    response = client.get("/api/admin/audit")
    assert response.status_code == 403
    assert "view_audit" in response.json()["detail"]


def test_can_view_audit_rules(user_factory):
    assert deps.can_view_audit(user_factory(roles=["Admin"]))
    assert deps.can_view_audit(user_factory(permissions=["view_audit"]))
    assert not deps.can_view_audit(user_factory(permissions=["manage_matches"]))
    assert not deps.can_view_audit(None)


def test_logout_requires_a_session(client):
    assert client.post("/api/users/logout").status_code == 401


def _request(headers=None, client_host="10.0.0.5"):
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "headers": raw, "client": (client_host, 1234)})


def test_client_ip_prefers_forwarded_header():
    assert client_ip(_request()) == "10.0.0.5"
    assert client_ip(_request({"X-Forwarded-For": "200.1.1.1, 10.0.0.1"})) == "200.1.1.1"
    assert client_ip(None) is None


def test_guest_cannot_download_backup(client):
    assert client.get("/api/admin/audit/backup").status_code == 401


@pytest.mark.parametrize("roles,perms", [
    (["ProPlayer"], []),
    (["MatchAdmin"], ["view_audit", "manage_users"]),  # ver la auditoría no alcanza para bajar la base
])
def test_only_admin_role_can_download_backup(client, user_factory, roles, perms):
    _as(user_factory(roles=roles, permissions=perms))
    assert client.get("/api/admin/audit/backup").status_code == 403


def test_backup_filename_has_db_name_and_timestamp():
    from datetime import datetime
    from app.services.db_backup_service import backup_filename
    assert backup_filename(datetime(2026, 12, 12, 9, 5, 7)) == "backup_test_20261212_090507.bak"
