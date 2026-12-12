"""audit: evento DB_BACKUP (descarga de backup de la base)

Revision ID: f2b8d4e6a0c1
Revises: e5f1a7c3b9d2
Create Date: 2026-12-12 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f2b8d4e6a0c1'
down_revision: Union[str, Sequence[str], None] = 'e5f1a7c3b9d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE audit_event_enum ADD VALUE IF NOT EXISTS 'DB_BACKUP'")


def downgrade() -> None:
    """Downgrade schema."""
    # Postgres no permite quitar un valor de un enum: se recrea el tipo sin DB_BACKUP.
    op.execute("DELETE FROM audit_logs WHERE event = 'DB_BACKUP'")
    op.execute("ALTER TYPE audit_event_enum RENAME TO audit_event_enum_old")
    op.execute("CREATE TYPE audit_event_enum AS ENUM ('LOGIN', 'LOGOUT', 'LOGIN_FAILED')")
    op.execute(
        "ALTER TABLE audit_logs ALTER COLUMN event TYPE audit_event_enum "
        "USING event::text::audit_event_enum"
    )
    op.execute("DROP TYPE audit_event_enum_old")
