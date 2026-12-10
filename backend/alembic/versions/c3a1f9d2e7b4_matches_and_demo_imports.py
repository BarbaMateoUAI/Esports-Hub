"""matches management and demo imports

Revision ID: c3a1f9d2e7b4
Revises: 8f0c5ba35ebc
Create Date: 2026-11-20 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c3a1f9d2e7b4'
down_revision: Union[str, Sequence[str], None] = '8f0c5ba35ebc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

match_status_enum = postgresql.ENUM('UPCOMING', 'LIVE', 'FINISHED', name='match_status_enum', create_type=False)
demo_import_status_enum = postgresql.ENUM(
    'NO_DEMO', 'PROCESSING', 'PENDING_VALIDATION', 'CONFIRMED', 'ERROR',
    name='demo_import_status_enum', create_type=False
)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    match_status_enum.create(bind, checkfirst=True)
    demo_import_status_enum.create(bind, checkfirst=True)

    # --- matches: torneo opcional + estado, mapa y resultado ---
    op.alter_column('matches', 'tournament_id', existing_type=sa.Integer(), nullable=True)
    op.add_column('matches', sa.Column('map_name', sa.String(length=50), nullable=True))
    op.add_column('matches', sa.Column('status', match_status_enum, nullable=False, server_default='UPCOMING'))
    op.add_column('matches', sa.Column('score_a', sa.Integer(), nullable=True))
    op.add_column('matches', sa.Column('score_b', sa.Integer(), nullable=True))
    op.add_column('matches', sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=True))

    # --- alineación del partido ---
    op.create_table('match_lineups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('match_id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('pro_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['pro_id'], ['pro_profiles.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('match_id', 'pro_id', name='uq_match_lineup_player')
    )
    op.create_index(op.f('ix_match_lineups_id'), 'match_lineups', ['id'], unique=False)
    op.create_index(op.f('ix_match_lineups_match_id'), 'match_lineups', ['match_id'], unique=False)

    # --- importación de demos ---
    op.create_table('demo_imports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('match_id', sa.Integer(), nullable=False),
    sa.Column('file_path', sa.String(length=500), nullable=False),
    sa.Column('original_filename', sa.String(length=255), nullable=True),
    sa.Column('file_hash', sa.String(length=64), nullable=False),
    sa.Column('status', demo_import_status_enum, nullable=False),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('demo_map_name', sa.String(length=50), nullable=True),
    sa.Column('total_rounds', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.Column('confirmed_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_demo_imports_id'), 'demo_imports', ['id'], unique=False)
    op.create_index(op.f('ix_demo_imports_match_id'), 'demo_imports', ['match_id'], unique=False)
    op.create_index(op.f('ix_demo_imports_file_hash'), 'demo_imports', ['file_hash'], unique=True)

    # --- stats parseadas temporales (sin SteamID) ---
    op.create_table('demo_parsed_groups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('demo_import_id', sa.Integer(), nullable=False),
    sa.Column('group_key', sa.String(length=10), nullable=False),
    sa.Column('clan_name', sa.String(length=100), nullable=True),
    sa.Column('starting_side', sa.String(length=5), nullable=True),
    sa.Column('rounds_won', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['demo_import_id'], ['demo_imports.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('demo_import_id', 'group_key', name='uq_demo_group_key')
    )
    op.create_index(op.f('ix_demo_parsed_groups_id'), 'demo_parsed_groups', ['id'], unique=False)
    op.create_index(op.f('ix_demo_parsed_groups_demo_import_id'), 'demo_parsed_groups', ['demo_import_id'], unique=False)

    op.create_table('demo_parsed_players',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('parsed_name', sa.String(length=100), nullable=False),
    sa.Column('kills', sa.Integer(), nullable=False),
    sa.Column('deaths', sa.Integer(), nullable=False),
    sa.Column('assists', sa.Integer(), nullable=False),
    sa.Column('headshot_kills', sa.Integer(), nullable=False),
    sa.Column('damage', sa.Integer(), nullable=False),
    sa.Column('rounds_played', sa.Integer(), nullable=False),
    sa.Column('adr', sa.Float(), nullable=False),
    sa.Column('hs_pct', sa.Float(), nullable=False),
    sa.Column('kast', sa.Float(), nullable=True),
    sa.Column('rating', sa.Float(), nullable=True),
    sa.ForeignKeyConstraint(['group_id'], ['demo_parsed_groups.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_demo_parsed_players_id'), 'demo_parsed_players', ['id'], unique=False)
    op.create_index(op.f('ix_demo_parsed_players_group_id'), 'demo_parsed_players', ['group_id'], unique=False)

    # --- asignaciones (separadas de las stats parseadas) ---
    op.create_table('demo_group_assignments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['demo_parsed_groups.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('group_id')
    )
    op.create_index(op.f('ix_demo_group_assignments_id'), 'demo_group_assignments', ['id'], unique=False)

    op.create_table('demo_player_assignments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parsed_player_id', sa.Integer(), nullable=False),
    sa.Column('pro_id', sa.Integer(), nullable=True),
    sa.Column('ignored', sa.Boolean(), server_default='false', nullable=False),
    sa.ForeignKeyConstraint(['parsed_player_id'], ['demo_parsed_players.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['pro_id'], ['pro_profiles.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parsed_player_id')
    )
    op.create_index(op.f('ix_demo_player_assignments_id'), 'demo_player_assignments', ['id'], unique=False)

    # --- stats definitivas por jugador ---
    op.add_column('match_player_stats', sa.Column('team_id', sa.Integer(), nullable=True))
    op.add_column('match_player_stats', sa.Column('demo_import_id', sa.Integer(), nullable=True))
    op.add_column('match_player_stats', sa.Column('headshot_kills', sa.Integer(), nullable=True))
    op.add_column('match_player_stats', sa.Column('damage', sa.Integer(), nullable=True))
    op.add_column('match_player_stats', sa.Column('adr', sa.Float(), nullable=True))
    op.add_column('match_player_stats', sa.Column('hs_pct', sa.Float(), nullable=True))
    op.add_column('match_player_stats', sa.Column('kast', sa.Float(), nullable=True))
    op.create_foreign_key('match_player_stats_team_id_fkey', 'match_player_stats', 'teams', ['team_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('match_player_stats_demo_import_id_fkey', 'match_player_stats', 'demo_imports', ['demo_import_id'], ['id'], ondelete='CASCADE')

    # --- stats definitivas por equipo ---
    op.create_table('match_team_stats',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('match_id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('demo_import_id', sa.Integer(), nullable=True),
    sa.Column('rounds_won', sa.Integer(), nullable=True),
    sa.Column('kills', sa.Integer(), nullable=False),
    sa.Column('deaths', sa.Integer(), nullable=False),
    sa.Column('assists', sa.Integer(), nullable=False),
    sa.Column('damage', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['demo_import_id'], ['demo_imports.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('match_id', 'team_id', name='uq_match_team_stat')
    )
    op.create_index(op.f('ix_match_team_stats_id'), 'match_team_stats', ['id'], unique=False)
    op.create_index(op.f('ix_match_team_stats_match_id'), 'match_team_stats', ['match_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_match_team_stats_match_id'), table_name='match_team_stats')
    op.drop_index(op.f('ix_match_team_stats_id'), table_name='match_team_stats')
    op.drop_table('match_team_stats')

    op.drop_constraint('match_player_stats_demo_import_id_fkey', 'match_player_stats', type_='foreignkey')
    op.drop_constraint('match_player_stats_team_id_fkey', 'match_player_stats', type_='foreignkey')
    for col in ('kast', 'hs_pct', 'adr', 'damage', 'headshot_kills', 'demo_import_id', 'team_id'):
        op.drop_column('match_player_stats', col)

    op.drop_index(op.f('ix_demo_player_assignments_id'), table_name='demo_player_assignments')
    op.drop_table('demo_player_assignments')
    op.drop_index(op.f('ix_demo_group_assignments_id'), table_name='demo_group_assignments')
    op.drop_table('demo_group_assignments')
    op.drop_index(op.f('ix_demo_parsed_players_group_id'), table_name='demo_parsed_players')
    op.drop_index(op.f('ix_demo_parsed_players_id'), table_name='demo_parsed_players')
    op.drop_table('demo_parsed_players')
    op.drop_index(op.f('ix_demo_parsed_groups_demo_import_id'), table_name='demo_parsed_groups')
    op.drop_index(op.f('ix_demo_parsed_groups_id'), table_name='demo_parsed_groups')
    op.drop_table('demo_parsed_groups')
    op.drop_index(op.f('ix_demo_imports_file_hash'), table_name='demo_imports')
    op.drop_index(op.f('ix_demo_imports_match_id'), table_name='demo_imports')
    op.drop_index(op.f('ix_demo_imports_id'), table_name='demo_imports')
    op.drop_table('demo_imports')

    op.drop_index(op.f('ix_match_lineups_match_id'), table_name='match_lineups')
    op.drop_index(op.f('ix_match_lineups_id'), table_name='match_lineups')
    op.drop_table('match_lineups')

    for col in ('created_at', 'score_b', 'score_a', 'status', 'map_name'):
        op.drop_column('matches', col)
    # Si existen partidos sin torneo, no se puede volver a NOT NULL.
    op.execute("DELETE FROM matches WHERE tournament_id IS NULL")
    op.alter_column('matches', 'tournament_id', existing_type=sa.Integer(), nullable=False)

    bind = op.get_bind()
    demo_import_status_enum.drop(bind, checkfirst=True)
    match_status_enum.drop(bind, checkfirst=True)
