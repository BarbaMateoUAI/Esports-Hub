"""trazabilidad: tabla data_change_logs + triggers sobre contracts y transfer_offers

Cada INSERT / UPDATE / DELETE sobre un elemento crítico queda registrado con la fila
anterior (old_data), la nueva (new_data), los campos que cambiaron, el usuario de la
aplicación que hizo el cambio y la fecha. El usuario lo informa la API al inicio de cada
transacción con set_config('app.user_id' / 'app.user_email', ..., true); si el cambio no
viene de la API (consola, script) queda el usuario de la base.

Revision ID: b9d3f5a1c7e4
Revises: a7c3e9f1b5d2
Create Date: 2026-12-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b9d3f5a1c7e4'
down_revision: Union[str, Sequence[str], None] = 'a7c3e9f1b5d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

AUDITED_TABLES = ("contracts", "transfer_offers")

AUDIT_FUNCTION = r"""
CREATE OR REPLACE FUNCTION log_data_change() RETURNS trigger AS $$
DECLARE
    v_old jsonb;
    v_new jsonb;
    v_fields text[];
    v_record_id integer;
    v_user_id integer;
    v_user_email varchar(255);
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN v_old := to_jsonb(OLD); END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN v_new := to_jsonb(NEW); END IF;

    IF TG_OP = 'UPDATE' THEN
        SELECT array_agg(n.key ORDER BY n.key) INTO v_fields
        FROM jsonb_each(v_new) AS n
        WHERE n.value IS DISTINCT FROM v_old -> n.key;
        IF v_fields IS NULL THEN
            RETURN NEW;  -- UPDATE sin cambios reales: no se registra
        END IF;
    ELSE
        SELECT array_agg(k ORDER BY k) INTO v_fields
        FROM jsonb_object_keys(COALESCE(v_new, v_old)) AS k;
    END IF;

    v_record_id := (COALESCE(v_new, v_old) ->> 'id')::integer;
    v_user_id := NULLIF(current_setting('app.user_id', true), '')::integer;
    v_user_email := COALESCE(NULLIF(current_setting('app.user_email', true), ''), 'db:' || session_user);

    INSERT INTO data_change_logs (table_name, record_id, operation, old_data, new_data,
                                  changed_fields, user_id, user_email, changed_at)
    VALUES (TG_TABLE_NAME, v_record_id, TG_OP, v_old, v_new, v_fields,
            (SELECT id FROM users WHERE id = v_user_id), v_user_email, now());

    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'data_change_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('table_name', sa.String(length=63), nullable=False),
        sa.Column('record_id', sa.Integer(), nullable=False),
        sa.Column('operation', sa.String(length=6), nullable=False),
        sa.Column('old_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('changed_fields', postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('user_email', sa.String(length=255), nullable=False),
        sa.Column('changed_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("operation IN ('INSERT', 'UPDATE', 'DELETE')", name='ck_data_change_logs_operation'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_data_change_logs_record', 'data_change_logs', ['table_name', 'record_id'])
    op.create_index('ix_data_change_logs_changed_at', 'data_change_logs', ['changed_at'])
    op.create_index('ix_data_change_logs_user_id', 'data_change_logs', ['user_id'])

    op.execute(AUDIT_FUNCTION)
    for table in AUDITED_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table}_audit AFTER INSERT OR UPDATE OR DELETE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION log_data_change()"
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table in AUDITED_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_audit ON {table}")
    op.execute("DROP FUNCTION IF EXISTS log_data_change()")
    op.drop_index('ix_data_change_logs_user_id', table_name='data_change_logs')
    op.drop_index('ix_data_change_logs_changed_at', table_name='data_change_logs')
    op.drop_index('ix_data_change_logs_record', table_name='data_change_logs')
    op.drop_table('data_change_logs')
