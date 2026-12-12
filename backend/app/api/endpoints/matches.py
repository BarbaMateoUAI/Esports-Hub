import hashlib
import os
import uuid
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_current_user_optional, require_manage_matches, can_manage_matches
from app.core.config import settings
from app.models.esports import Contract, ContractState, Team
from app.models.matches import (
    DemoGroupAssignment, DemoImport, DemoImportStatus, DemoParsedGroup, DemoParsedPlayer,
    DemoPlayerAssignment, Match, MatchLineup, MatchPlayerStat, MatchStatus, MatchTeamStat, Tournament,
)
from app.models.users import CS2Role, ProProfile, User
from app.schemas.matches import (
    AssignmentsPayload, DemoImportResponse, DemoValidationResponse, LineupEntry, LineupUpdate,
    MatchCreate, MatchDetailResponse, MatchResponse, MatchUpdate,
    ParsedGroupValidation, ParsedPlayerValidation, PlayerOption, PlayerStatResponse, TeamSimple,
    TeamStatResponse, TournamentCreate, TournamentResponse, ValidationIssues,
)
from app.services.demo_assignment import GroupInput, PlayerInput, name_similarity, suggest_matches, validate_assignment
from app.services.demo_import_service import process_demo_import
from app.services.match_status_service import now as status_now, sync_time_based_statuses
from app.services.states.context import MatchContext

router = APIRouter()

NON_PLAYER_ROLES = {CS2Role.COACH, CS2Role.ANALYST}
CHUNK_SIZE = 1024 * 1024


# ======================= Helpers =======================

async def _get_match(db: AsyncSession, match_id: int, detail: bool = False) -> Match:
    options = [
        selectinload(Match.team_a),
        selectinload(Match.team_b),
        selectinload(Match.tournament),
        selectinload(Match.demo_imports),
    ]
    if detail:
        options += [
            selectinload(Match.lineups).selectinload(MatchLineup.pro),
            selectinload(Match.stats).selectinload(MatchPlayerStat.pro),
            selectinload(Match.team_stats),
        ]
    match = (await db.execute(
        select(Match).options(*options).where(Match.id == match_id).execution_options(populate_existing=True)
    )).scalars().first()
    if not match:
        raise HTTPException(status_code=404, detail="Partido no encontrado")
    return match


def _latest_import(match: Match) -> Optional[DemoImport]:
    if not match.demo_imports:
        return None
    return max(match.demo_imports, key=lambda d: d.id)


def _match_response(match: Match) -> MatchResponse:
    latest = _latest_import(match)
    return MatchResponse(
        id=match.id,
        tournament=TournamentResponse.model_validate(match.tournament) if match.tournament else None,
        team_a=TeamSimple.model_validate(match.team_a),
        team_b=TeamSimple.model_validate(match.team_b),
        scheduled_time=match.scheduled_time,
        map_name=match.map_name,
        status=match.status,
        score_a=match.score_a,
        score_b=match.score_b,
        demo_status=latest.status if latest else DemoImportStatus.NO_DEMO,
    )


def _match_detail_response(match: Match) -> MatchDetailResponse:
    base = _match_response(match)
    return MatchDetailResponse(
        **base.model_dump(),
        lineups=[LineupEntry.model_validate(l) for l in match.lineups],
        player_stats=[PlayerStatResponse.model_validate(s) for s in sorted(match.stats, key=lambda s: -s.kills)],
        team_stats=[TeamStatResponse.model_validate(s) for s in match.team_stats],
    )


async def _current_roster_pro_ids(db: AsyncSession, team_id: int) -> List[int]:
    result = await db.execute(
        select(Contract)
        .options(selectinload(Contract.pro))
        .where(Contract.team_id == team_id, Contract.status == ContractState.ACTIVE, Contract.is_deleted == False)  # noqa: E712
    )
    pro_ids = []
    for c in result.scalars().all():
        roles = set(c.pro.roles_in_game or []) if c.pro else set()
        if roles and roles.issubset(NON_PLAYER_ROLES):
            continue  # coaches / analistas no juegan
        if c.pro_id not in pro_ids:
            pro_ids.append(c.pro_id)
    return pro_ids


async def _get_import_for_match(db: AsyncSession, match_id: int) -> Optional[DemoImport]:
    result = await db.execute(
        select(DemoImport).where(DemoImport.match_id == match_id).order_by(DemoImport.id.desc())
    )
    return result.scalars().first()


async def _load_import_full(db: AsyncSession, import_id: int) -> DemoImport:
    result = await db.execute(
        select(DemoImport)
        .options(
            selectinload(DemoImport.groups).selectinload(DemoParsedGroup.assignment),
            selectinload(DemoImport.groups).selectinload(DemoParsedGroup.players).selectinload(DemoParsedPlayer.assignment),
        )
        .where(DemoImport.id == import_id)
        .execution_options(populate_existing=True)
    )
    return result.scalars().first()


def _remove_file(path: Optional[str]) -> None:
    if path and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


# ======================= Público =======================

@router.get("/permissions")
async def get_match_permissions(current_user: Optional[User] = Depends(get_current_user_optional)):
    """Indica al frontend si el usuario actual puede gestionar partidos (la validación real está en cada endpoint)."""
    return {"can_manage": can_manage_matches(current_user)}


@router.get("/tournaments", response_model=List[TournamentResponse])
async def list_tournaments(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Tournament).order_by(Tournament.start_date.desc().nullslast(), Tournament.id.desc()))
    return result.scalars().all()


@router.get("", response_model=List[MatchResponse])
async def list_matches(
    status_filter: Optional[List[MatchStatus]] = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
):
    await sync_time_based_statuses(db)
    query = select(Match).options(
        selectinload(Match.team_a), selectinload(Match.team_b),
        selectinload(Match.tournament), selectinload(Match.demo_imports),
    )
    if status_filter:
        query = query.where(Match.status.in_(status_filter))
    if status_filter and set(status_filter) <= {MatchStatus.FINISHED, MatchStatus.AWAITING_DEMO}:
        query = query.order_by(Match.scheduled_time.desc().nullslast())
    else:
        query = query.order_by(Match.scheduled_time.asc().nullslast())
    result = await db.execute(query)
    return [_match_response(m) for m in result.scalars().all()]


@router.get("/players", response_model=List[PlayerOption])
async def list_player_options(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    """Jugadores disponibles para ajustar alineaciones (con su equipo actual)."""
    pros = (await db.execute(select(ProProfile).order_by(ProProfile.nickname))).scalars().all()
    contracts = (await db.execute(
        select(Contract).options(selectinload(Contract.team))
        .where(Contract.status == ContractState.ACTIVE, Contract.is_deleted == False)  # noqa: E712
    )).scalars().all()
    team_by_pro = {c.pro_id: c.team for c in contracts}
    return [
        PlayerOption(
            id=p.id, nickname=p.nickname, full_name=p.full_name,
            current_team_id=team_by_pro[p.id].id if p.id in team_by_pro else None,
            current_team_name=team_by_pro[p.id].name if p.id in team_by_pro else None,
        )
        for p in pros
    ]


@router.get("/{match_id}", response_model=MatchDetailResponse)
async def get_match(match_id: int, db: AsyncSession = Depends(get_db)):
    await sync_time_based_statuses(db, match_id)
    match = await _get_match(db, match_id, detail=True)
    return _match_detail_response(match)


# ======================= Gestión (manage_matches) =======================

@router.post("/tournaments", response_model=TournamentResponse, status_code=201)
async def create_tournament(
    data: TournamentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    if not data.name.strip():
        raise HTTPException(status_code=400, detail="El nombre del torneo es obligatorio")
    if data.start_date and data.end_date and data.end_date < data.start_date:
        raise HTTPException(status_code=400, detail="La fecha de fin no puede ser anterior a la de inicio")
    tournament = Tournament(name=data.name.strip(), start_date=data.start_date, end_date=data.end_date)
    db.add(tournament)
    await db.commit()
    await db.refresh(tournament)
    return tournament


@router.post("", response_model=MatchDetailResponse, status_code=201)
async def create_match(
    data: MatchCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    if data.team_a_id == data.team_b_id:
        raise HTTPException(status_code=400, detail="Los dos equipos no pueden ser el mismo")
    teams = (await db.execute(select(Team).where(Team.id.in_([data.team_a_id, data.team_b_id])))).scalars().all()
    if len(teams) != 2:
        raise HTTPException(status_code=404, detail="Alguno de los equipos no existe")
    if data.tournament_id is not None:
        if not (await db.execute(select(Tournament).where(Tournament.id == data.tournament_id))).scalars().first():
            raise HTTPException(status_code=404, detail="Torneo no encontrado")

    match = Match(
        team_a_id=data.team_a_id,
        team_b_id=data.team_b_id,
        scheduled_time=data.scheduled_time,
        tournament_id=data.tournament_id,
        map_name=(data.map_name or "").strip() or None,
        status=MatchStatus.UPCOMING,
    )
    MatchContext(match).sync_with_clock(status_now())
    db.add(match)
    await db.flush()

    # La alineación se inicializa con el plantel actual (foto del momento)
    used: set[int] = set()
    for team_id in (data.team_a_id, data.team_b_id):
        for pro_id in await _current_roster_pro_ids(db, team_id):
            if pro_id in used:
                continue
            used.add(pro_id)
            db.add(MatchLineup(match_id=match.id, team_id=team_id, pro_id=pro_id))

    await db.commit()
    return _match_detail_response(await _get_match(db, match.id, detail=True))


@router.patch("/{match_id}", response_model=MatchDetailResponse)
async def update_match(
    match_id: int,
    data: MatchUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    match = await _get_match(db, match_id)
    fields = data.model_fields_set

    if "tournament_id" in fields and data.tournament_id is not None:
        if not (await db.execute(select(Tournament).where(Tournament.id == data.tournament_id))).scalars().first():
            raise HTTPException(status_code=404, detail="Torneo no encontrado")
    for s in (data.score_a, data.score_b):
        if s is not None and s < 0:
            raise HTTPException(status_code=400, detail="El resultado no puede ser negativo")
    if "scheduled_time" in fields and data.scheduled_time is None:
        raise HTTPException(status_code=400, detail="La fecha y hora son obligatorias")

    if "scheduled_time" in fields and data.scheduled_time != match.scheduled_time:
        MatchContext(match).reschedule(data.scheduled_time, status_now())
    for f in ("tournament_id", "score_a", "score_b"):
        if f in fields:
            setattr(match, f, getattr(data, f))
    if "map_name" in fields:
        match.map_name = (data.map_name or "").strip() or None

    await db.commit()
    return _match_detail_response(await _get_match(db, match_id, detail=True))


@router.post("/{match_id}/status/awaiting-demo", response_model=MatchDetailResponse)
async def mark_match_awaiting_demo(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    """El partido terminó pero todavía falta cargar la demo (solo desde 'en juego')."""
    await sync_time_based_statuses(db, match_id)
    match = await _get_match(db, match_id)
    MatchContext(match).mark_awaiting_demo()
    await db.commit()
    return _match_detail_response(await _get_match(db, match_id, detail=True))


@router.post("/{match_id}/status/live", response_model=MatchDetailResponse)
async def resume_match_live(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    """Deshace 'esperando demo' (vuelve a depender de la hora)."""
    match = await _get_match(db, match_id)
    MatchContext(match).resume_live(status_now())
    await db.commit()
    return _match_detail_response(await _get_match(db, match_id, detail=True))


@router.delete("/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_match(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    match = await _get_match(db, match_id)
    if any(d.status == DemoImportStatus.PROCESSING for d in match.demo_imports):
        raise HTTPException(status_code=409, detail="Hay una demo procesándose; esperá a que termine")
    paths = [d.file_path for d in match.demo_imports]
    await db.delete(match)
    await db.commit()
    for p in paths:
        _remove_file(p)


@router.put("/{match_id}/lineup", response_model=MatchDetailResponse)
async def update_lineup(
    match_id: int,
    data: LineupUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    match = await _get_match(db, match_id)
    a_ids, b_ids = list(dict.fromkeys(data.team_a_pro_ids)), list(dict.fromkeys(data.team_b_pro_ids))
    if set(a_ids) & set(b_ids):
        raise HTTPException(status_code=400, detail="Un jugador no puede estar en las dos alineaciones")

    all_ids = set(a_ids) | set(b_ids)
    if all_ids:
        found = (await db.execute(select(ProProfile.id).where(ProProfile.id.in_(all_ids)))).scalars().all()
        if len(set(found)) != len(all_ids):
            raise HTTPException(status_code=404, detail="Alguno de los jugadores no existe")

    await db.execute(delete(MatchLineup).where(MatchLineup.match_id == match_id))
    for team_id, ids in ((match.team_a_id, a_ids), (match.team_b_id, b_ids)):
        for pro_id in ids:
            db.add(MatchLineup(match_id=match_id, team_id=team_id, pro_id=pro_id))
    await db.commit()
    return _match_detail_response(await _get_match(db, match_id, detail=True))


# ======================= Demos =======================

@router.get("/{match_id}/demo", response_model=DemoImportResponse)
async def get_demo_status(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    await _get_match(db, match_id)
    demo_import = await _get_import_for_match(db, match_id)
    if not demo_import:
        return DemoImportResponse(status=DemoImportStatus.NO_DEMO)
    return demo_import


@router.post("/{match_id}/demo", response_model=DemoImportResponse, status_code=202)
async def upload_demo(
    match_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    await sync_time_based_statuses(db, match_id)
    match = await _get_match(db, match_id)
    # Solo se sube la demo de un partido que ya empezó (en juego / esperando demo)
    MatchContext(match).check_can_upload_demo()

    filename = file.filename or ""
    if not filename.lower().endswith(".dem"):
        raise HTTPException(status_code=400, detail="El archivo debe tener extensión .dem")

    existing = await _get_import_for_match(db, match_id)
    if existing and existing.status != DemoImportStatus.ERROR:
        raise HTTPException(
            status_code=409,
            detail="El partido ya tiene una demo cargada. Eliminala antes de subir otra.",
        )

    # Guardar en disco por chunks, calculando hash y controlando el tamaño
    max_bytes = settings.DEMO_MAX_SIZE_MB * 1024 * 1024
    os.makedirs(settings.DEMO_STORAGE_DIR, exist_ok=True)
    dest_path = os.path.join(settings.DEMO_STORAGE_DIR, f"{uuid.uuid4()}.dem")
    sha = hashlib.sha256()
    size = 0
    try:
        with open(dest_path, "wb") as out:
            while chunk := await file.read(CHUNK_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"La demo supera el tamaño máximo permitido ({settings.DEMO_MAX_SIZE_MB} MB)",
                    )
                sha.update(chunk)
                out.write(chunk)
    except HTTPException:
        _remove_file(dest_path)
        raise

    if size == 0:
        _remove_file(dest_path)
        raise HTTPException(status_code=400, detail="El archivo está vacío")

    file_hash = sha.hexdigest()
    duplicate = (await db.execute(select(DemoImport).where(DemoImport.file_hash == file_hash))).scalars().first()
    if duplicate and not (duplicate.match_id == match_id and duplicate.status == DemoImportStatus.ERROR):
        _remove_file(dest_path)
        raise HTTPException(
            status_code=409,
            detail=f"Esta demo ya fue cargada (partido #{duplicate.match_id}).",
        )

    # Si había una importación con error en este partido, se reemplaza
    if existing and existing.status == DemoImportStatus.ERROR:
        _remove_file(existing.file_path)
        await db.delete(existing)
        await db.flush()

    demo_import = DemoImport(
        match_id=match_id,
        file_path=dest_path,
        original_filename=filename[:255],
        file_hash=file_hash,
        status=DemoImportStatus.PROCESSING,
    )
    db.add(demo_import)
    await db.commit()
    await db.refresh(demo_import)

    background_tasks.add_task(process_demo_import, demo_import.id)
    return demo_import


@router.delete("/{match_id}/demo", status_code=status.HTTP_204_NO_CONTENT)
async def delete_demo(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    demo_import = await _get_import_for_match(db, match_id)
    if not demo_import:
        raise HTTPException(status_code=404, detail="El partido no tiene demo")
    if demo_import.status == DemoImportStatus.PROCESSING:
        raise HTTPException(status_code=409, detail="La demo se está procesando; esperá a que termine")
    path = demo_import.file_path
    if demo_import.status == DemoImportStatus.CONFIRMED:
        MatchContext(await _get_match(db, match_id)).on_demo_reverted()
    # Las stats definitivas generadas desde esta demo se borran en cascada (demo_import_id)
    await db.delete(demo_import)
    await db.commit()
    _remove_file(path)


async def _build_validation(db: AsyncSession, match: Match, demo_import: DemoImport) -> DemoValidationResponse:
    lineups = (await db.execute(
        select(MatchLineup).options(selectinload(MatchLineup.pro)).where(MatchLineup.match_id == match.id)
    )).scalars().all()
    lineup_by_team: dict[int, dict[int, str]] = {match.team_a_id: {}, match.team_b_id: {}}
    for l in lineups:
        lineup_by_team.setdefault(l.team_id, {})[l.pro_id] = l.pro.nickname

    teams = {match.team_a_id: match.team_a, match.team_b_id: match.team_b}
    groups_out: List[ParsedGroupValidation] = []
    used_suggested_teams: set[int] = {g.assignment.team_id for g in demo_import.groups if g.assignment}

    for g in demo_import.groups:
        team_id = g.assignment.team_id if g.assignment else None
        team_suggested = False
        if team_id is None and g.clan_name:
            best = max(
                (t for t in teams.values() if t.id not in used_suggested_teams),
                key=lambda t: name_similarity(g.clan_name, t.name),
                default=None,
            )
            if best and name_similarity(g.clan_name, best.name) >= 0.85:
                team_id, team_suggested = best.id, True
                used_suggested_teams.add(best.id)
        if team_id is None:
            # Sugerir el equipo cuya alineación coincide con más nombres del grupo
            names = {p.id: p.parsed_name for p in g.players}
            scores = {
                t_id: len(suggest_matches(names, lineup_by_team.get(t_id, {})))
                for t_id in teams if t_id not in used_suggested_teams
            }
            if scores:
                best_team, best_score = max(scores.items(), key=lambda kv: kv[1])
                if best_score > 0:
                    team_id, team_suggested = best_team, True
                    used_suggested_teams.add(best_team)

        # Sugerencias de jugadores: solo entre la alineación del equipo (asignado o sugerido)
        candidates = lineup_by_team.get(team_id, {}) if team_id else {}
        already_assigned = {p.assignment.pro_id for p in g.players if p.assignment and p.assignment.pro_id}
        unassigned = {p.id: p.parsed_name for p in g.players if not p.assignment}
        suggestions = suggest_matches(
            unassigned, {pid: n for pid, n in candidates.items() if pid not in already_assigned}
        )

        players_out = []
        for p in g.players:
            if p.assignment:
                pro_id, ignored, suggested = p.assignment.pro_id, p.assignment.ignored, False
            else:
                pro_id, ignored = suggestions.get(p.id), False
                suggested = pro_id is not None
            players_out.append(ParsedPlayerValidation(
                id=p.id, parsed_name=p.parsed_name, kills=p.kills, deaths=p.deaths, assists=p.assists,
                damage=p.damage, adr=p.adr, hs_pct=p.hs_pct, kast=p.kast, rating=p.rating,
                pro_id=pro_id, ignored=ignored, suggested=suggested,
            ))
        groups_out.append(ParsedGroupValidation(
            id=g.id, group_key=g.group_key, clan_name=g.clan_name, starting_side=g.starting_side,
            rounds_won=g.rounds_won, team_id=team_id, suggested=team_suggested, players=players_out,
        ))

    issues = _validate_saved(match, demo_import, lineup_by_team)
    return DemoValidationResponse(
        demo_import=DemoImportResponse.model_validate(demo_import),
        team_a=TeamSimple.model_validate(match.team_a),
        team_b=TeamSimple.model_validate(match.team_b),
        lineups=[LineupEntry.model_validate(l) for l in lineups],
        groups=groups_out,
        issues=issues,
    )


def _validate_saved(match: Match, demo_import: DemoImport, lineup_by_team: dict[int, dict[int, str]]) -> ValidationIssues:
    """Valida lo que está GUARDADO (las sugerencias no cuentan hasta que el admin las confirma)."""
    groups_in = [
        GroupInput(
            group_id=g.id, group_key=g.group_key,
            team_id=g.assignment.team_id if g.assignment else None,
            player_count=len(g.players),
        )
        for g in demo_import.groups
    ]
    players_in = [
        PlayerInput(
            parsed_player_id=p.id, group_id=g.id, parsed_name=p.parsed_name,
            pro_id=p.assignment.pro_id if p.assignment else None,
            ignored=p.assignment.ignored if p.assignment else False,
        )
        for g in demo_import.groups for p in g.players
    ]
    pro_names = {pid: n for team in lineup_by_team.values() for pid, n in team.items()}
    res = validate_assignment(
        groups_in, players_in, (match.team_a_id, match.team_b_id),
        {t: set(p.keys()) for t, p in lineup_by_team.items()}, pro_names,
    )
    return ValidationIssues(errors=res.errors, warnings=res.warnings)


async def _require_import(db: AsyncSession, match_id: int, allowed: set[DemoImportStatus]) -> DemoImport:
    demo_import = await _get_import_for_match(db, match_id)
    if not demo_import:
        raise HTTPException(status_code=404, detail="El partido no tiene demo")
    if demo_import.status not in allowed:
        raise HTTPException(
            status_code=409,
            detail=f"La demo está en estado {demo_import.status.value}; esta acción no está disponible",
        )
    return await _load_import_full(db, demo_import.id)


@router.get("/{match_id}/demo/validation", response_model=DemoValidationResponse)
async def get_demo_validation(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    match = await _get_match(db, match_id)
    demo_import = await _require_import(
        db, match_id, {DemoImportStatus.PENDING_VALIDATION, DemoImportStatus.CONFIRMED}
    )
    return await _build_validation(db, match, demo_import)


async def _save_assignments(db: AsyncSession, match: Match, demo_import: DemoImport, data: AssignmentsPayload) -> None:
    groups_by_id = {g.id: g for g in demo_import.groups}
    players_by_id = {p.id: p for g in demo_import.groups for p in g.players}

    for ga in data.groups:
        group = groups_by_id.get(ga.group_id)
        if group is None:
            raise HTTPException(status_code=400, detail=f"El grupo {ga.group_id} no pertenece a esta demo")
        if ga.team_id is not None and ga.team_id not in (match.team_a_id, match.team_b_id):
            raise HTTPException(status_code=400, detail="El equipo asignado no juega este partido")
        if ga.team_id is None:
            if group.assignment:
                await db.delete(group.assignment)
        elif group.assignment:
            group.assignment.team_id = ga.team_id
        else:
            db.add(DemoGroupAssignment(group_id=group.id, team_id=ga.team_id))

    for pa in data.players:
        player = players_by_id.get(pa.parsed_player_id)
        if player is None:
            raise HTTPException(status_code=400, detail=f"El jugador {pa.parsed_player_id} no pertenece a esta demo")
        if pa.pro_id is None and not pa.ignored:
            if player.assignment:
                await db.delete(player.assignment)
        elif player.assignment:
            player.assignment.pro_id = None if pa.ignored else pa.pro_id
            player.assignment.ignored = pa.ignored
        else:
            db.add(DemoPlayerAssignment(
                parsed_player_id=player.id, pro_id=None if pa.ignored else pa.pro_id, ignored=pa.ignored
            ))
    await db.commit()


@router.put("/{match_id}/demo/assignments", response_model=DemoValidationResponse)
async def save_demo_assignments(
    match_id: int,
    data: AssignmentsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    """Guarda un borrador de la asignación (no genera stats)."""
    match = await _get_match(db, match_id)
    demo_import = await _require_import(db, match_id, {DemoImportStatus.PENDING_VALIDATION})
    await _save_assignments(db, match, demo_import, data)
    demo_import = await _load_import_full(db, demo_import.id)
    return await _build_validation(db, match, demo_import)


@router.post("/{match_id}/demo/confirm", response_model=MatchDetailResponse)
async def confirm_demo(
    match_id: int,
    data: AssignmentsPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    """Guarda la asignación, la valida y genera las stats definitivas por jugador y por equipo."""
    match = await _get_match(db, match_id)
    demo_import = await _require_import(db, match_id, {DemoImportStatus.PENDING_VALIDATION})
    await _save_assignments(db, match, demo_import, data)
    demo_import = await _load_import_full(db, demo_import.id)

    validation = await _build_validation(db, match, demo_import)
    if validation.issues.errors:
        raise HTTPException(status_code=400, detail=validation.issues.model_dump())

    await db.execute(delete(MatchPlayerStat).where(MatchPlayerStat.match_id == match_id))
    await db.execute(delete(MatchTeamStat).where(MatchTeamStat.match_id == match_id))

    for g in demo_import.groups:
        team_id = g.assignment.team_id
        team_totals = {"kills": 0, "deaths": 0, "assists": 0, "damage": 0}
        for p in g.players:
            if p.assignment.ignored:
                continue
            db.add(MatchPlayerStat(
                match_id=match_id, pro_id=p.assignment.pro_id, team_id=team_id, demo_import_id=demo_import.id,
                kills=p.kills, deaths=p.deaths, assists=p.assists, headshot_kills=p.headshot_kills,
                damage=p.damage, adr=p.adr, hs_pct=p.hs_pct, kast=p.kast, rating=p.rating or 0.0,
                weapon_kills=p.weapon_kills,
            ))
            for k in team_totals:
                team_totals[k] += getattr(p, k)
        db.add(MatchTeamStat(
            match_id=match_id, team_id=team_id, demo_import_id=demo_import.id,
            rounds_won=g.rounds_won, **team_totals,
        ))

    MatchContext(match).on_demo_confirmed()
    demo_import.status = DemoImportStatus.CONFIRMED
    demo_import.confirmed_at = datetime.utcnow()
    await db.commit()
    return _match_detail_response(await _get_match(db, match_id, detail=True))


@router.post("/{match_id}/demo/reopen", response_model=DemoImportResponse)
async def reopen_demo_validation(
    match_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_manage_matches),
):
    """Vuelve a la validación sin re-subir la demo: borra las stats definitivas y conserva la asignación."""
    demo_import = await _require_import(db, match_id, {DemoImportStatus.CONFIRMED})
    await db.execute(delete(MatchPlayerStat).where(MatchPlayerStat.demo_import_id == demo_import.id))
    await db.execute(delete(MatchTeamStat).where(MatchTeamStat.demo_import_id == demo_import.id))
    MatchContext(await _get_match(db, match_id)).on_demo_reverted()
    demo_import.status = DemoImportStatus.PENDING_VALIDATION
    demo_import.confirmed_at = None
    await db.commit()
    await db.refresh(demo_import)
    return demo_import
