"""trazabilidad: estado inicial (SNAPSHOT) de los contratos y ofertas existentes

Los triggers solo registran cambios desde su creación. Para que cada contrato y oferta que
ya existía tenga su valor original, se guarda una fila SNAPSHOT con su estado al momento de
activar la trazabilidad. Las filas nuevas siguen llegando por los triggers.

Revision ID: c4e8a2d6f0b1
Revises: b9d3f5a1c7e4
Create Date: 2026-12-14 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4e8a2d6f0b1'
down_revision: Union[str, Sequence[str], None] = 'b9d3f5a1c7e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

AUDITED_TABLES = ("contracts", "transfer_offers")
SNAPSHOT_USER = "sistema: estado inicial"


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint('ck_data_change_logs_operation', 'data_change_logs', type_='check')
    op.create_check_constraint(
        'ck_data_change_logs_operation', 'data_change_logs',
        "operation IN ('INSERT', 'UPDATE', 'DELETE', 'SNAPSHOT')",
    )
    op.alter_column('data_change_logs', 'operation', type_=sa.String(length=8))
    for table in AUDITED_TABLES:
        op.execute(f"""
            INSERT INTO data_change_logs (table_name, record_id, operation, old_data, new_data,
                                          changed_fields, user_id, user_email, changed_at)
            SELECT '{table}', t.id, 'SNAPSHOT', NULL, to_jsonb(t),
                   (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(to_jsonb(t)) AS k),
                   NULL, '{SNAPSHOT_USER}', now()
            FROM {table} AS t
            WHERE NOT EXISTS (SELECT 1 FROM data_change_logs l
                              WHERE l.table_name = '{table}' AND l.record_id = t.id)
            ORDER BY t.id
        """)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM data_change_logs WHERE operation = 'SNAPSHOT'")
    op.drop_constraint('ck_data_change_logs_operation', 'data_change_logs', type_='check')
    op.alter_column('data_change_logs', 'operation', type_=sa.String(length=6))
    op.create_check_constraint(
        'ck_data_change_logs_operation', 'data_change_logs',
        "operation IN ('INSERT', 'UPDATE', 'DELETE')",
    )
