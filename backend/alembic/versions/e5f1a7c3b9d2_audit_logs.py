"""audit logs (login / logout) + permiso view_audit

Revision ID: e5f1a7c3b9d2
Revises: d8e2b4c6a1f3
Create Date: 2026-12-10 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e5f1a7c3b9d2'
down_revision: Union[str, Sequence[str], None] = 'd8e2b4c6a1f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

audit_event_enum = postgresql.ENUM('LOGIN', 'LOGOUT', 'LOGIN_FAILED', name='audit_event_enum', create_type=False)


def upgrade() -> None:
    """Upgrade schema."""
    audit_event_enum.create(op.get_bind(), checkfirst=True)
    op.create_table('audit_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('event', audit_event_enum, nullable=False),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_id'), 'audit_logs', ['id'], unique=False)
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_email'), 'audit_logs', ['email'], unique=False)
    op.create_index(op.f('ix_audit_logs_event'), 'audit_logs', ['event'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)

    # Permiso para ver la auditoría (el rol Admin lo tiene siempre; se puede asignar a otros roles)
    op.execute("""
        INSERT INTO permissions (name, description)
        SELECT 'view_audit', 'Puede ver los registros de auditoría (inicios y cierres de sesión)'
        WHERE NOT EXISTS (SELECT 1 FROM permissions WHERE name = 'view_audit')
    """)
    op.execute("""
        INSERT INTO role_permission (role_id, permission_id)
        SELECT r.id, p.id FROM roles r, permissions p
        WHERE r.name = 'Admin' AND p.name = 'view_audit'
          AND NOT EXISTS (SELECT 1 FROM role_permission rp WHERE rp.role_id = r.id AND rp.permission_id = p.id)
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM permissions WHERE name = 'view_audit'")  # role_permission/user_permission en cascada
    op.drop_index(op.f('ix_audit_logs_created_at'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_event'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_email'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_user_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_id'), table_name='audit_logs')
    op.drop_table('audit_logs')
    audit_event_enum.drop(op.get_bind(), checkfirst=True)
