"""
Esquemas PÚBLICOS de jugadores: nunca incluyen datos de contrato (salario, cláusula, duración).
"""
from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel
from app.models.users import CS2Role
from app.models.matches import MatchStatus


class PublicTeam(BaseModel):
    id: int
    name: str
    country: Optional[str] = None
    logo_url: Optional[str] = None
    class Config:
        from_attributes = True


class PlayerListItem(BaseModel):
    id: int
    nickname: str
    full_name: str
    photo_url: Optional[str] = None
    country: Optional[str] = None
    roles_in_game: List[CS2Role] = []
    current_team: Optional[PublicTeam] = None


class TeamPeriod(BaseModel):
    team: PublicTeam
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None   # None = sigue en el equipo
    is_current: bool = False
    days: int = 0


class PlayerMatch(BaseModel):
    match_id: int
    scheduled_time: Optional[datetime] = None
    status: MatchStatus
    map_name: Optional[str] = None
    tournament_name: Optional[str] = None
    team: PublicTeam
    opponent: PublicTeam
    team_score: Optional[int] = None
    opponent_score: Optional[int] = None
    result: Optional[str] = None  # "W" / "L" / "D" / None
    has_stats: bool = False
    kills: Optional[int] = None
    deaths: Optional[int] = None
    assists: Optional[int] = None
    adr: Optional[float] = None
    hs_pct: Optional[float] = None
    rating: Optional[float] = None


class PlayerTotals(BaseModel):
    matches_with_stats: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    kd: Optional[float] = None
    adr: Optional[float] = None
    hs_pct: Optional[float] = None
    kast: Optional[float] = None
    rating: Optional[float] = None


class WeaponKills(BaseModel):
    weapon: str
    kills: int


class PlayerProfile(BaseModel):
    id: int
    nickname: str
    full_name: str
    photo_url: Optional[str] = None
    country: Optional[str] = None
    age: Optional[int] = None
    roles_in_game: List[CS2Role] = []
    current_team: Optional[PublicTeam] = None
    team_history: List[TeamPeriod] = []
    matches: List[PlayerMatch] = []
    totals: PlayerTotals
    weapon_kills: List[WeaponKills] = []
    matches_with_weapon_data: int = 0  # partidos con stats que tienen el desglose por arma
    date_from: Optional[date] = None
    date_to: Optional[date] = None
