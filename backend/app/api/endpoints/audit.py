import asyncio
import os
from datetime import date, datetime, time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from starlette.background import BackgroundTask

from app.api.deps import get_db, require_admin_role, require_view_audit
from app.models.audit import AuditEvent, AuditLog
from app.models.users import User
from app.services.audit_service import record_event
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
