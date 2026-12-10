"""Registro de eventos de auditoría (inicio/cierre de sesión)."""
import logging
from typing import Optional

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent, AuditLog

logger = logging.getLogger(__name__)


def client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return request.client.host[:45] if request.client else None


async def record_event(
    db: AsyncSession,
    event: AuditEvent,
    email: str,
    request: Optional[Request] = None,
    user_id: Optional[int] = None,
) -> None:
    """
    Guarda el evento en su propio commit. Un fallo de auditoría se loguea pero
    no debe impedir que el usuario inicie o cierre sesión.
    """
    try:
        db.add(AuditLog(
            user_id=user_id,
            email=(email or "")[:255],
            event=event,
            ip_address=client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:255] if request else None,
        ))
        await db.commit()
    except Exception:  # noqa: BLE001
        await db.rollback()
        logger.exception("No se pudo registrar el evento de auditoría %s", event.value)
