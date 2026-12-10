"""
Permisos de los endpoints de partidos: solo Admin o usuarios con 'manage_matches' pueden escribir.
Se valida en el backend llamando a los endpoints directamente.
"""
import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.main import app


class _NoDB:
    """Si un endpoint llegara a tocar la base sin permiso, el test falla."""
    def __getattr__(self, name):
        raise AssertionError(f"No debería accederse a la base de datos (db.{name})")


async def _no_db():
    yield _NoDB()


WRITE_ENDPOINTS = [
    ("post", "/api/matches", {"json": {"team_a_id": 1, "team_b_id": 2, "scheduled_time": "2026-12-01T18:00:00"}}),
    ("post", "/api/matches/tournaments", {"json": {"name": "Copa"}}),
    ("patch", "/api/matches/1", {"json": {"map_name": "de_nuke"}}),
    ("post", "/api/matches/1/status/awaiting-demo", {}),
    ("post", "/api/matches/1/status/live", {}),
    ("put", "/api/matches/1/lineup", {"json": {"team_a_pro_ids": [], "team_b_pro_ids": []}}),
    ("delete", "/api/matches/1", {}),
    ("post", "/api/matches/1/demo", {"files": {"file": ("demo.dem", b"fake", "application/octet-stream")}}),
    ("get", "/api/matches/1/demo", {}),
    ("delete", "/api/matches/1/demo", {}),
    ("get", "/api/matches/1/demo/validation", {}),
    ("put", "/api/matches/1/demo/assignments", {"json": {"groups": [], "players": []}}),
    ("post", "/api/matches/1/demo/confirm", {"json": {"groups": [], "players": []}}),
    ("post", "/api/matches/1/demo/reopen", {}),
    ("get", "/api/matches/players", {}),
]


@pytest.fixture
def client():
    app.dependency_overrides[deps.get_db] = _no_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _as(user):
    async def _override():
        return user
    app.dependency_overrides[deps.get_current_user] = _override


@pytest.mark.parametrize("method,url,kwargs", WRITE_ENDPOINTS)
def test_guest_gets_401(client, method, url, kwargs):
    response = getattr(client, method)(url, **kwargs)
    assert response.status_code == 401


@pytest.mark.parametrize("method,url,kwargs", WRITE_ENDPOINTS)
@pytest.mark.parametrize("roles,perms", [
    (["ProPlayer"], []),
    (["TeamOwner"], []),
    (["Moderador"], ["view_all", "manage_users"]),  # otros permisos de admin no alcanzan
])
def test_non_manager_gets_403(client, user_factory, method, url, kwargs, roles, perms):
    _as(user_factory(roles=roles, permissions=perms))
    response = getattr(client, method)(url, **kwargs)
    assert response.status_code == 403
    assert "manage_matches" in response.json()["detail"]


def test_can_manage_matches_rules(user_factory):
    assert deps.can_manage_matches(user_factory(roles=["Admin"]))
    assert deps.can_manage_matches(user_factory(permissions=["manage_matches"]))
    assert not deps.can_manage_matches(user_factory(roles=["ProPlayer"], permissions=["view_all"]))
    assert not deps.can_manage_matches(None)
    deleted = user_factory(roles=["Admin"])
    deleted.is_deleted = True
    assert not deps.can_manage_matches(deleted)


@pytest.mark.parametrize("url", ["/api/players", "/api/players/1"])
def test_player_endpoints_are_public(client, url):
    """Sin token no debe responder 401/403 (falla al tocar la base falsa, lo que prueba que no pidió sesión)."""
    with pytest.raises(AssertionError, match="base de datos"):
        client.get(url)


def test_permissions_endpoint_for_guest(client):
    response = client.get("/api/matches/permissions")
    assert response.status_code == 200
    assert response.json() == {"can_manage": False}
