import enum
from datetime import datetime
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, ForeignKey, DateTime, Enum, Integer
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from app.db.database import Base

if TYPE_CHECKING:
    from app.models.users import User


class AuditEvent(enum.Enum):
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    LOGIN_FAILED = "LOGIN_FAILED"
    DB_BACKUP = "DB_BACKUP"


class AuditLog(Base):
    """
    Registro de auditoría de sesiones. El email se guarda como copia para que el registro
    siga siendo legible aunque el usuario se elimine (user_id queda en NULL).
    """
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    event: Mapped[AuditEvent] = mapped_column(Enum(AuditEvent, name="audit_event_enum", native_enum=True), index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)

    user: Mapped[Optional["User"]] = relationship()


class DataChangeLog(Base):
    """
    Trazabilidad de elementos críticos (contratos y ofertas de traspaso). Las filas las
    escribe el trigger log_data_change() de PostgreSQL, nunca la aplicación: así queda
    registrado cualquier cambio, venga de la API o de un acceso directo a la base.
    """
    __tablename__ = "data_change_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    table_name: Mapped[str] = mapped_column(String(63))
    record_id: Mapped[int] = mapped_column(Integer)
    operation: Mapped[str] = mapped_column(String(8))  # INSERT / UPDATE / DELETE / SNAPSHOT (estado inicial)
    old_data: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    new_data: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    changed_fields: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    user_email: Mapped[str] = mapped_column(String(255))
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
