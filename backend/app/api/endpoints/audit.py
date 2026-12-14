import asyncio
import os
from datetime import date, datetime, time
from typing import Any, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from starlette.background import BackgroundTask

from app.api.deps import get_db, require_admin_role, require_view_audit
from app.models.audit import AuditEvent, AuditLog, DataChangeLog
from app.models.esports import Team
from app.models.users import ProProfile, User
from app.services.audit_service import record_event
from app.services.change_tracking import action_label, field_changes
from app.services.db_backup_service import BackupError, backup_filename, create_backup_file

router = APIRouter()


class AuditLogResponse(BaseModel):
    id: int
    user_id: Optional[int] = None
    email: str
    event: AuditEvent
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: datetime
    class Config:
        from_attributes = True


class AuditLogPage(BaseModel):
    items: List[AuditLogResponse]
    total: int
    page: int
    page_size: int


@router.get("", response_model=AuditLogPage)
async def list_audit_logs(
    search: Optional[str] = Query(None, max_length=255, description="Filtra por email"),
    user_id: Optional[int] = None,
    event: Optional[List[AuditEvent]] = Query(None),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_view_audit),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="La fecha 'desde' no puede ser posterior a la fecha 'hasta'")

    filters = []
    if search and search.strip():
        filters.append(AuditLog.email.ilike(f"%{search.strip()}%"))
    if user_id is not None:
        filters.append(AuditLog.user_id == user_id)
    if event:
        filters.append(AuditLog.event.in_(event))
    if date_from:
        filters.append(AuditLog.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        filters.append(AuditLog.created_at <= datetime.combine(date_to, time.max))

    total = (await db.execute(select(func.count(AuditLog.id)).where(*filters))).scalar() or 0
    items = (await db.execute(
        select(AuditLog).where(*filters)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return AuditLogPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/backup")
async def download_database_backup(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_role),
):
    """Descarga un backup completo de la base (.bak, formato custom de pg_dump). Solo rol Admin; queda registrado en la auditoría."""
    try:
        path = await asyncio.to_thread(create_backup_file)
    except BackupError as e:
        raise HTTPException(status_code=500, detail=str(e))

    await record_event(db, AuditEvent.DB_BACKUP, current_user.email, request, user_id=current_user.id)
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=backup_filename(),
        background=BackgroundTask(os.remove, path),
    )


# --- Trazabilidad de elementos críticos (contratos y ofertas de traspaso) -------------

class FieldChange(BaseModel):
    field: str
    old: Any = None
    new: Any = None


class DataChangeResponse(BaseModel):
    id: int
    table_name: str
    record_id: int
    record_label: str
    operation: str
    action: str
    user_id: Optional[int] = None
    user_email: str
    changed_at: datetime
    changes: List[FieldChange]


class DataChangePage(BaseModel):
    items: List[DataChangeResponse]
    total: int
    page: int
    page_size: int


async def _record_labels(db: AsyncSession, logs: List[DataChangeLog]) -> dict:
    """Arma una descripción legible de cada registro (jugador y equipos) a partir de los datos guardados."""
    pro_ids, team_ids = set(), set()
    for log in logs:
        data = log.new_data or log.old_data or {}
        if data.get("pro_id"): pro_ids.add(data["pro_id"])
        for key in ("team_id", "from_team_id", "to_team_id"):
            if data.get(key): team_ids.add(data[key])
    pros = dict((await db.execute(select(ProProfile.id, ProProfile.nickname).where(ProProfile.id.in_(pro_ids)))).all()) if pro_ids else {}
    teams = dict((await db.execute(select(Team.id, Team.name).where(Team.id.in_(team_ids)))).all()) if team_ids else {}

    labels = {}
    for log in logs:
        d = log.new_data or log.old_data or {}
        pro = pros.get(d.get("pro_id"), f"jugador #{d.get('pro_id')}")
        if log.table_name == "contracts":
            team = teams.get(d.get("team_id"), f"equipo #{d.get('team_id')}")
            labels[log.id] = f"Contrato #{log.record_id} · {pro} – {team}"
        else:
            # from_team ofrece por el jugador; to_team es el equipo que hoy lo tiene
            buyer = teams.get(d.get("from_team_id"), f"equipo #{d.get('from_team_id')}")
            owner = teams.get(d.get("to_team_id"), f"equipo #{d.get('to_team_id')}")
            labels[log.id] = f"Oferta #{log.record_id} · {buyer} por {pro} ({owner})"
    return labels


@router.get("/changes", response_model=DataChangePage)
async def list_data_changes(
    table_name: Optional[Literal["contracts", "transfer_offers"]] = None,
    record_id: Optional[int] = Query(None, ge=1),
    operation: Optional[Literal["INSERT", "UPDATE", "DELETE", "SNAPSHOT"]] = None,
    search: Optional[str] = Query(None, max_length=255, description="Filtra por email del usuario"),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_view_audit),
):
    """Historial de altas, modificaciones y bajas de contratos y ofertas, con valores originales y nuevos."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="La fecha 'desde' no puede ser posterior a la fecha 'hasta'")

    filters = []
    if table_name:
        filters.append(DataChangeLog.table_name == table_name)
    if record_id is not None:
        filters.append(DataChangeLog.record_id == record_id)
    if operation:
        filters.append(DataChangeLog.operation == operation)
    if search and search.strip():
        filters.append(DataChangeLog.user_email.ilike(f"%{search.strip()}%"))
    if date_from:
        filters.append(DataChangeLog.changed_at >= datetime.combine(date_from, time.min))
    if date_to:
        filters.append(DataChangeLog.changed_at <= datetime.combine(date_to, time.max))

    total = (await db.execute(select(func.count(DataChangeLog.id)).where(*filters))).scalar() or 0
    logs = (await db.execute(
        select(DataChangeLog).where(*filters)
        .order_by(DataChangeLog.changed_at.desc(), DataChangeLog.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    labels = await _record_labels(db, logs)
    items = [
        DataChangeResponse(
            id=log.id, table_name=log.table_name, record_id=log.record_id, record_label=labels[log.id],
            operation=log.operation, action=action_label(log.operation, log.old_data, log.new_data),
            user_id=log.user_id, user_email=log.user_email, changed_at=log.changed_at,
            changes=field_changes(log.operation, log.old_data, log.new_data, log.changed_fields),
        )
        for log in logs
    ]
    return DataChangePage(items=items, total=total, page=page, page_size=page_size)
