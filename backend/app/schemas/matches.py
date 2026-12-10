from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from app.models.matches import MatchStatus, DemoImportStatus

# ---------- Torneos ----------
class TournamentCreate(BaseModel):
    name: str
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class TournamentResponse(BaseModel):
    id: int
    name: str
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    class Config:
        from_attributes = True

# ---------- Partidos ----------
class TeamSimple(BaseModel):
    id: int
    name: str
    country: Optional[str] = None
    logo_url: Optional[str] = None
    class Config:
        from_attributes = True

class ProSimple(BaseModel):
    id: int
    nickname: str
    full_name: Optional[str] = None
    photo_url: Optional[str] = None
    class Config:
        from_attributes = True

class LineupEntry(BaseModel):
    team_id: int
    pro: ProSimple
    class Config:
        from_attributes = True

class MatchCreate(BaseModel):
    team_a_id: int
    team_b_id: int
    scheduled_time: datetime
    tournament_id: Optional[int] = None
    map_name: Optional[str] = None


class MatchUpdate(BaseModel):
    """Solo se actualizan los campos enviados (permite enviar null para limpiar torneo/mapa/resultado)."""
    scheduled_time: Optional[datetime] = None
    tournament_id: Optional[int] = None
    map_name: Optional[str] = None
    score_a: Optional[int] = None
    score_b: Optional[int] = None


class MatchStatusUpdate(BaseModel):
    status: MatchStatus

class LineupUpdate(BaseModel):
    team_a_pro_ids: List[int] = []
    team_b_pro_ids: List[int] = []

class MatchResponse(BaseModel):
    id: int
    tournament: Optional[TournamentResponse] = None
    team_a: TeamSimple
    team_b: TeamSimple
    scheduled_time: Optional[datetime] = None
    map_name: Optional[str] = None
    status: MatchStatus
    score_a: Optional[int] = None
    score_b: Optional[int] = None
    demo_status: DemoImportStatus = DemoImportStatus.NO_DEMO

class PlayerStatResponse(BaseModel):
    pro: ProSimple
    team_id: Optional[int] = None
    kills: int
    deaths: int
    assists: int
    damage: Optional[int] = None
    adr: Optional[float] = None
    hs_pct: Optional[float] = None
    kast: Optional[float] = None
    rating: Optional[float] = None
    class Config:
        from_attributes = True

class TeamStatResponse(BaseModel):
    team_id: int
    rounds_won: Optional[int] = None
    kills: int
    deaths: int
    assists: int
    damage: int
    class Config:
        from_attributes = True

class MatchDetailResponse(MatchResponse):
    lineups: List[LineupEntry] = []
    player_stats: List[PlayerStatResponse] = []
    team_stats: List[TeamStatResponse] = []

class PlayerOption(BaseModel):
    id: int
    nickname: str
    full_name: Optional[str] = None
    current_team_id: Optional[int] = None
    current_team_name: Optional[str] = None

# ---------- Demos ----------
class DemoImportResponse(BaseModel):
    id: Optional[int] = None
    status: DemoImportStatus
    original_filename: Optional[str] = None
    error_message: Optional[str] = None
    demo_map_name: Optional[str] = None
    total_rounds: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    class Config:
        from_attributes = True

class ParsedPlayerValidation(BaseModel):
    id: int
    parsed_name: str
    kills: int
    deaths: int
    assists: int
    damage: int
    adr: float
    hs_pct: float
    kast: Optional[float] = None
    rating: Optional[float] = None
    pro_id: Optional[int] = None
    ignored: bool = False
    suggested: bool = False   # True si pro_id es una sugerencia aún no guardada

class ParsedGroupValidation(BaseModel):
    id: int
    group_key: str
    clan_name: Optional[str] = None
    starting_side: Optional[str] = None
    rounds_won: Optional[int] = None
    team_id: Optional[int] = None
    suggested: bool = False
    players: List[ParsedPlayerValidation] = []

class ValidationIssues(BaseModel):
    errors: List[str] = []
    warnings: List[str] = []

class DemoValidationResponse(BaseModel):
    demo_import: DemoImportResponse
    team_a: TeamSimple
    team_b: TeamSimple
    lineups: List[LineupEntry] = []
    groups: List[ParsedGroupValidation] = []
    issues: ValidationIssues

class GroupAssignmentIn(BaseModel):
    group_id: int
    team_id: Optional[int] = None

class PlayerAssignmentIn(BaseModel):
    parsed_player_id: int
    pro_id: Optional[int] = None
    ignored: bool = False

class AssignmentsPayload(BaseModel):
    groups: List[GroupAssignmentIn] = []
    players: List[PlayerAssignmentIn] = []
