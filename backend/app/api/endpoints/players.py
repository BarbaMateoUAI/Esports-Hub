"""
Endpoints PÚBLICOS de jugadores (no requieren sesión).
Nunca exponen datos de contrato: solo equipo y fechas de permanencia.
"""
from datetime import date, datetime, time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.models.esports import Contract, ContractState, Team
from app.models.matches import Match, MatchLineup, MatchPlayerStat, MatchStatus
from app.models.users import ProProfile, User
from app.services.match_status_service import sync_time_based_statuses
from app.schemas.players import (
    PlayerListItem, PlayerMatch, PlayerProfile, PlayerTotals, PublicTeam, TeamPeriod, WeaponKills,
)
from app.services.player_stats import (
    Period, StatRow, age_from_birth_date, aggregate_weapon_kills, build_team_periods, compute_totals,
    match_result, period_days,
)

router = APIRouter()

VISIBLE_CONTRACT_STATES = (ContractState.ACTIVE, ContractState.FINISHED)
# Partidos que ya se jugaron (aunque todavía no tengan demo)
PLAYED_MATCH_STATES = (MatchStatus.AWAITING_DEMO, MatchStatus.FINISHED)


def _visible_pros_query():
    """Jugadores cuya cuenta no está dada de baja."""
    return select(ProProfile).join(User, User.id == ProProfile.user_id).where(User.is_deleted == False)  # noqa: E712


async def _current_teams(db: AsyncSession, pro_ids: List[int]) -> dict[int, Team]:
    if not pro_ids:
        return {}
    contracts = (await db.execute(
        select(Contract).options(selectinload(Contract.team))
        .where(
            Contract.pro_id.in_(pro_ids),
            Contract.status == ContractState.ACTIVE,
            Contract.is_deleted == False,  # noqa: E712
        )
        .order_by(Contract.start_date.desc().nullslast())
    )).scalars().all()
    result: dict[int, Team] = {}
    for c in contracts:
        result.setdefault(c.pro_id, c.team)
    return result


@router.get("", response_model=List[PlayerListItem])
async def list_players(
    search: Optional[str] = Query(None, max_length=100),
    db: AsyncSession = Depends(get_db),
):
    query = _visible_pros_query().order_by(ProProfile.nickname)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(or_(ProProfile.nickname.ilike(term), ProProfile.full_name.ilike(term)))
    pros = (await db.execute(query)).scalars().all()
    teams = await _current_teams(db, [p.id for p in pros])
    return [
        PlayerListItem(
            id=p.id, nickname=p.nickname, full_name=p.full_name, photo_url=p.photo_url,
            country=p.country or None, roles_in_game=p.roles_in_game or [],
            current_team=PublicTeam.model_validate(teams[p.id]) if p.id in teams else None,
        )
        for p in pros
    ]


@router.get("/{pro_id}", response_model=PlayerProfile)
async def get_player_profile(
    pro_id: int,
    date_from: Optional[date] = Query(None, description="Filtra partidos y estadísticas desde esta fecha (inclusive)"),
    date_to: Optional[date] = Query(None, description="Filtra partidos y estadísticas hasta esta fecha (inclusive)"),
    db: AsyncSession = Depends(get_db),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="La fecha 'desde' no puede ser posterior a la fecha 'hasta'")

    pro = (await db.execute(_visible_pros_query().where(ProProfile.id == pro_id))).scalars().first()
    if not pro:
        raise HTTPException(status_code=404, detail="Jugador no encontrado")

    await sync_time_based_statuses(db)
    now = datetime.now()

    # --- Historial de equipos (solo fechas, sin datos del contrato) ---
    contracts = (await db.execute(
        select(Contract).options(selectinload(Contract.team))
        .where(
            Contract.pro_id == pro_id,
            Contract.status.in_(VISIBLE_CONTRACT_STATES),
            Contract.is_deleted == False,  # noqa: E712
        )
    )).scalars().all()
    teams_by_id = {c.team_id: c.team for c in contracts}
    def _period_end(c: Contract) -> Optional[datetime]:
        if c.status == ContractState.ACTIVE:
            return None  # sigue en el equipo
        # Un contrato finalizado no puede terminar en el futuro: algunos conservan la fecha de fin
        # planificada en vez de la real. Si no tiene fecha, se toma la de inicio.
        end = c.end_date or c.start_date
        return min(end, now) if end else None

    periods = build_team_periods(
        [Period(team_id=c.team_id, start=c.start_date, end=_period_end(c)) for c in contracts],
        now,
    )
    team_history = [
        TeamPeriod(
            team=PublicTeam.model_validate(teams_by_id[p.team_id]),
            start_date=p.start, end_date=p.end, is_current=p.end is None, days=period_days(p, now),
        )
        for p in periods
    ]
    current = next((h.team for h in team_history if h.is_current), None)

    # --- Partidos jugados (con stats confirmadas, o en la alineación de un partido finalizado) ---
    match_filters = []
    if date_from:
        match_filters.append(Match.scheduled_time >= datetime.combine(date_from, time.min))
    if date_to:
        match_filters.append(Match.scheduled_time <= datetime.combine(date_to, time.max))

    match_options = [
        selectinload(Match.team_a), selectinload(Match.team_b),
        selectinload(Match.tournament), selectinload(Match.team_stats),
    ]
    stats = (await db.execute(
        select(MatchPlayerStat)
        .join(Match, Match.id == MatchPlayerStat.match_id)
        .options(selectinload(MatchPlayerStat.match).options(*match_options))
        .where(MatchPlayerStat.pro_id == pro_id, *match_filters)
    )).scalars().all()
    stats_by_match = {s.match_id: s for s in stats}

    lineups = (await db.execute(
        select(MatchLineup)
        .join(Match, Match.id == MatchLineup.match_id)
        .options(selectinload(MatchLineup.match).options(*match_options))
        .where(MatchLineup.pro_id == pro_id, Match.status.in_(PLAYED_MATCH_STATES), *match_filters)
    )).scalars().all()

    entries: dict[int, tuple[Match, Optional[int], Optional[MatchPlayerStat]]] = {}
    for s in stats:
        entries[s.match_id] = (s.match, s.team_id, s)
    for l in lineups:
        if l.match_id not in entries:
            entries[l.match_id] = (l.match, l.team_id, None)

    matches_out: List[PlayerMatch] = []
    stat_rows: List[StatRow] = []
    weapon_data: List[dict] = []
    wins = draws = losses = 0
    for match, team_id, stat in entries.values():
        if team_id not in (match.team_a_id, match.team_b_id):
            continue
        is_a = team_id == match.team_a_id
        team, opponent = (match.team_a, match.team_b) if is_a else (match.team_b, match.team_a)

        team_score, opp_score = (match.score_a, match.score_b) if is_a else (match.score_b, match.score_a)
        rounds_by_team = {ts.team_id: ts.rounds_won for ts in match.team_stats}
        if team_score is None or opp_score is None:
            team_score, opp_score = rounds_by_team.get(team.id), rounds_by_team.get(opponent.id)
        played = match.status in PLAYED_MATCH_STATES or stat is not None
        result = match_result(team_score, opp_score) if played else None
        if result == "W":
            wins += 1
        elif result == "L":
            losses += 1
        elif result == "D":
            draws += 1

        matches_out.append(PlayerMatch(
            match_id=match.id, scheduled_time=match.scheduled_time, status=match.status,
            map_name=match.map_name, tournament_name=match.tournament.name if match.tournament else None,
            team=PublicTeam.model_validate(team), opponent=PublicTeam.model_validate(opponent),
            team_score=team_score, opponent_score=opp_score, result=result,
            has_stats=stat is not None,
            kills=stat.kills if stat else None, deaths=stat.deaths if stat else None,
            assists=stat.assists if stat else None, adr=stat.adr if stat else None,
            hs_pct=stat.hs_pct if stat else None, rating=(stat.rating or None) if stat else None,
        ))
        if stat:
            if stat.weapon_kills is not None:
                weapon_data.append(stat.weapon_kills)
            known_rounds = [r for r in rounds_by_team.values() if r is not None]
            stat_rows.append(StatRow(
                kills=stat.kills, deaths=stat.deaths, assists=stat.assists, damage=stat.damage,
                headshot_kills=stat.headshot_kills, adr=stat.adr, kast=stat.kast, rating=stat.rating,
                rounds=sum(known_rounds) if len(known_rounds) == 2 else None,
            ))

    matches_out.sort(key=lambda m: m.scheduled_time or datetime.min, reverse=True)
    totals = PlayerTotals(**compute_totals(stat_rows), wins=wins, draws=draws, losses=losses)

    return PlayerProfile(
        id=pro.id, nickname=pro.nickname, full_name=pro.full_name, photo_url=pro.photo_url,
        country=pro.country or None, age=age_from_birth_date(pro.birth_date, now.date()),
        roles_in_game=pro.roles_in_game or [], current_team=current,
        team_history=team_history, matches=matches_out, totals=totals,
        weapon_kills=[WeaponKills(**w) for w in aggregate_weapon_kills(weapon_data)],
        matches_with_weapon_data=len(weapon_data),
        date_from=date_from, date_to=date_to,
    )
