import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Settings exige variables de Postgres; para los tests no se conecta a ninguna base.
for var, value in {
    "POSTGRES_USER": "test", "POSTGRES_PASSWORD": "test", "POSTGRES_SERVER": "localhost",
    "POSTGRES_PORT": "5432", "POSTGRES_DB": "test",
}.items():
    os.environ.setdefault(var, value)


def make_user(roles=(), permissions=()):
    """Usuario falso con la misma forma que el modelo User (roles / all_permissions)."""
    perms = [SimpleNamespace(name=p) for p in permissions]
    return SimpleNamespace(
        id=1, email="test@test", is_deleted=False,
        roles=[SimpleNamespace(name=r) for r in roles],
        all_permissions=perms, specific_permissions=perms, person=None,
    )


@pytest.fixture
def user_factory():
    return make_user
