"""kills por arma en las stats de demos y de partidos

Revision ID: a7c3e9f1b5d2
Revises: f2b8d4e6a0c1
Create Date: 2026-12-12 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c3e9f1b5d2'
down_revision: Union[str, Sequence[str], None] = 'f2b8d4e6a0c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('demo_parsed_players', sa.Column('weapon_kills', sa.JSON(), nullable=True))
    op.add_column('match_player_stats', sa.Column('weapon_kills', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('match_player_stats', 'weapon_kills')
    op.drop_column('demo_parsed_players', 'weapon_kills')
