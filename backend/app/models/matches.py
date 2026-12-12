import enum
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Integer, ForeignKey, DateTime, Float, Text, Enum, Boolean, UniqueConstraint, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from app.db.database import Base

if TYPE_CHECKING:
    from app.models.esports import Team
    from app.models.users import ProProfile, User

class MatchStatus(enum.Enum):
    UPCOMING = "UPCOMING"           # Próximo: todavía no llegó la hora
    LIVE = "LIVE"                   # En juego: ya pasó la hora programada
    AWAITING_DEMO = "AWAITING_DEMO" # Terminó pero falta cargar la demo (lo marca el admin)
    FINISHED = "FINISHED"           # Terminado: demo cargada y estadísticas confirmadas

class DemoImportStatus(enum.Enum):
    NO_DEMO = "NO_DEMO"
    PROCESSING = "PROCESSING"
    PENDING_VALIDATION = "PENDING_VALIDATION"
    CONFIRMED = "CONFIRMED"
    ERROR = "ERROR"

class Tournament(Base):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    start_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    end_date: Mapped[Optional[datetime]] = mapped_column(DateTime)

    matches: Mapped[List["Match"]] = relationship(back_populates="tournament", cascade="all, delete-orphan")

class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    tournament_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"), nullable=True)

    team_a_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    team_b_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))

    scheduled_time: Mapped[Optional[datetime]] = mapped_column(DateTime)
    demo_url: Mapped[Optional[str]] = mapped_column(String(255))

    map_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[MatchStatus] = mapped_column(
        Enum(MatchStatus, name="match_status_enum", native_enum=True),
        default=MatchStatus.UPCOMING,
        server_default=MatchStatus.UPCOMING.value,
    )
    score_a: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    score_b: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, server_default=func.now(), nullable=True)

    tournament: Mapped[Optional["Tournament"]] = relationship(back_populates="matches")
    team_a: Mapped["Team"] = relationship(foreign_keys=[team_a_id])
    team_b: Mapped["Team"] = relationship(foreign_keys=[team_b_id])

    lineups: Mapped[List["MatchLineup"]] = relationship(back_populates="match", cascade="all, delete-orphan")
    stats: Mapped[List["MatchPlayerStat"]] = relationship(back_populates="match", cascade="all, delete-orphan")
    team_stats: Mapped[List["MatchTeamStat"]] = relationship(back_populates="match", cascade="all, delete-orphan")
    demo_imports: Mapped[List["DemoImport"]] = relationship(back_populates="match", cascade="all, delete-orphan")
    comments: Mapped[List["ForumComment"]] = relationship(back_populates="match", cascade="all, delete-orphan")

class MatchLineup(Base):
    """
    Foto del plantel de cada equipo al momento del partido (los jugadores pueden cambiar de equipo luego).
    """
    __tablename__ = "match_lineups"
    __table_args__ = (UniqueConstraint("match_id", "pro_id", name="uq_match_lineup_player"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    pro_id: Mapped[int] = mapped_column(ForeignKey("pro_profiles.id", ondelete="CASCADE"))

    match: Mapped["Match"] = relationship(back_populates="lineups")
    team: Mapped["Team"] = relationship()
    pro: Mapped["ProProfile"] = relationship()

class DemoImport(Base):
    """
    Importación de una demo (.dem) para un partido. El hash permite detectar duplicados.
    """
    __tablename__ = "demo_imports"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    file_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[Optional[str]] = mapped_column(String(255))
    file_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[DemoImportStatus] = mapped_column(
        Enum(DemoImportStatus, name="demo_import_status_enum", native_enum=True),
        default=DemoImportStatus.PROCESSING,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    demo_map_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    total_rounds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    match: Mapped["Match"] = relationship(back_populates="demo_imports")
    groups: Mapped[List["DemoParsedGroup"]] = relationship(
        back_populates="demo_import", cascade="all, delete-orphan", order_by="DemoParsedGroup.group_key"
    )

class DemoParsedGroup(Base):
    """
    Grupo de jugadores detectado en la demo (un equipo real, no un bando CT/T).
    """
    __tablename__ = "demo_parsed_groups"
    __table_args__ = (UniqueConstraint("demo_import_id", "group_key", name="uq_demo_group_key"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    demo_import_id: Mapped[int] = mapped_column(ForeignKey("demo_imports.id", ondelete="CASCADE"), index=True)
    group_key: Mapped[str] = mapped_column(String(10))  # "A" / "B"
    clan_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    starting_side: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)  # "ct" / "t"
    rounds_won: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    demo_import: Mapped["DemoImport"] = relationship(back_populates="groups")
    players: Mapped[List["DemoParsedPlayer"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="DemoParsedPlayer.id"
    )
    assignment: Mapped[Optional["DemoGroupAssignment"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", uselist=False
    )

class DemoParsedPlayer(Base):
    """
    Estadísticas temporales de un jugador tal como vinieron del parseo.
    NO se guarda el SteamID: solo el nombre del parse.
    """
    __tablename__ = "demo_parsed_players"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("demo_parsed_groups.id", ondelete="CASCADE"), index=True)
    parsed_name: Mapped[str] = mapped_column(String(100))

    kills: Mapped[int] = mapped_column(Integer, default=0)
    deaths: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    headshot_kills: Mapped[int] = mapped_column(Integer, default=0)
    damage: Mapped[int] = mapped_column(Integer, default=0)
    rounds_played: Mapped[int] = mapped_column(Integer, default=0)
    adr: Mapped[float] = mapped_column(Float, default=0.0)
    hs_pct: Mapped[float] = mapped_column(Float, default=0.0)
    kast: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # Kills por arma {"ak47": 12, ...}; NULL en demos parseadas antes de que existiera el dato
    weapon_kills: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    group: Mapped["DemoParsedGroup"] = relationship(back_populates="players")
    assignment: Mapped[Optional["DemoPlayerAssignment"]] = relationship(
        back_populates="parsed_player", cascade="all, delete-orphan", uselist=False
    )

class DemoGroupAssignment(Base):
    """Relación grupo de la demo -> equipo del partido (asignada manualmente por el admin)."""
    __tablename__ = "demo_group_assignments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("demo_parsed_groups.id", ondelete="CASCADE"), unique=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))

    group: Mapped["DemoParsedGroup"] = relationship(back_populates="assignment")

class DemoPlayerAssignment(Base):
    """Relación jugador del parse -> jugador de la web, o marcado como ignorado."""
    __tablename__ = "demo_player_assignments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    parsed_player_id: Mapped[int] = mapped_column(ForeignKey("demo_parsed_players.id", ondelete="CASCADE"), unique=True)
    pro_id: Mapped[Optional[int]] = mapped_column(ForeignKey("pro_profiles.id", ondelete="CASCADE"), nullable=True)
    ignored: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    parsed_player: Mapped["DemoParsedPlayer"] = relationship(back_populates="assignment")

class MatchPlayerStat(Base):
    """
    Estadísticas definitivas de un jugador en una partida en particular (solo tras la confirmación del admin).
    """
    __tablename__ = "match_player_stats"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    pro_id: Mapped[int] = mapped_column(ForeignKey("pro_profiles.id", ondelete="CASCADE"))
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=True)
    demo_import_id: Mapped[Optional[int]] = mapped_column(ForeignKey("demo_imports.id", ondelete="CASCADE"), nullable=True)

    kills: Mapped[int] = mapped_column(Integer, default=0)
    deaths: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    headshot_kills: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    damage: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    adr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hs_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    kast: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    rating: Mapped[float] = mapped_column(Float, default=0.0)
    weapon_kills: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    match: Mapped["Match"] = relationship(back_populates="stats")
    pro: Mapped["ProProfile"] = relationship()

class MatchTeamStat(Base):
    """Estadísticas definitivas de un equipo en el partido (solo tras la confirmación del admin)."""
    __tablename__ = "match_team_stats"
    __table_args__ = (UniqueConstraint("match_id", "team_id", name="uq_match_team_stat"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    demo_import_id: Mapped[Optional[int]] = mapped_column(ForeignKey("demo_imports.id", ondelete="CASCADE"), nullable=True)

    rounds_won: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    kills: Mapped[int] = mapped_column(Integer, default=0)
    deaths: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    damage: Mapped[int] = mapped_column(Integer, default=0)

    match: Mapped["Match"] = relationship(back_populates="team_stats")
    team: Mapped["Team"] = relationship()

class ForumComment(Base):
    """
    Comentarios de los usuarios en la página del partido, simulando la funcionalidad de foros de HLTV.
    """
    __tablename__ = "forum_comments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    match: Mapped["Match"] = relationship(back_populates="comments")
    user: Mapped["User"] = relationship()
