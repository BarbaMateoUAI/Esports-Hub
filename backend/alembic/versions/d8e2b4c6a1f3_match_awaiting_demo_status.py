"""match status AWAITING_DEMO + recalcular estados existentes

Revision ID: d8e2b4c6a1f3
Revises: c3a1f9d2e7b4
Create Date: 2026-12-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'd8e2b4c6a1f3'
down_revision: Union[str, Sequence[str], None] = 'c3a1f9d2e7b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Un valor nuevo de un enum no puede usarse en la misma transacción en la que se agrega
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE match_status_enum ADD VALUE IF NOT EXISTS 'AWAITING_DEMO'")

    # Terminado = tiene una demo confirmada
    op.execute("""
        UPDATE matches SET status = 'FINISHED'
        WHERE EXISTS (SELECT 1 FROM demo_imports d WHERE d.match_id = matches.id AND d.status = 'CONFIRMED')
    """)
    # Marcados como finalizados a mano pero sin demo confirmada -> esperando demo
    op.execute("""
        UPDATE matches SET status = 'AWAITING_DEMO'
        WHERE status = 'FINISHED'
          AND NOT EXISTS (SELECT 1 FROM demo_imports d WHERE d.match_id = matches.id AND d.status = 'CONFIRMED')
    """)
    # Próximo / en juego según la hora
    op.execute("UPDATE matches SET status = 'LIVE' WHERE status = 'UPCOMING' AND scheduled_time <= now()")
    op.execute("UPDATE matches SET status = 'UPCOMING' WHERE status = 'LIVE' AND scheduled_time > now()")


def downgrade() -> None:
    """Downgrade schema."""
    # Postgres no permite quitar valores de un enum: se deja el valor y se migran los datos.
    op.execute("UPDATE matches SET status = 'FINISHED' WHERE status = 'AWAITING_DEMO'")
