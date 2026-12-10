from abc import ABC, abstractmethod
from typing import Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from app.models.esports import Contract, TransferOffer

class BaseContractState(ABC):
    def __init__(self, context):
        self.context = context

    @property
    def db(self) -> AsyncSession:
        return self.context.db

    @property
    def contract(self) -> Contract:
        return self.context.contract

    @abstractmethod
    async def process_transition(self, new_status: str, current_user: Any, **kwargs):
        """Processes the state transition based on the requested new_status."""
        pass

    def raise_invalid_transition(self, new_status: str):
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid transition from {self.contract.status.value} to {new_status}"
        )

class BaseMatchState(ABC):
    """
    Estado de un partido. Cada evento tiene un comportamiento por defecto (transición inválida
    o "no hace nada") y cada estado concreto redefine solo los eventos que acepta.
    """
    label: str = ""

    def __init__(self, context):
        self.context = context

    @property
    def match(self):
        return self.context.match

    def set_status(self, status) -> None:
        self.match.status = status

    # --- Eventos automáticos ---
    def sync_with_clock(self, now) -> None:
        """Transiciones que dependen solo de la hora (por defecto, ninguna)."""

    def on_demo_confirmed(self) -> None:
        self.raise_invalid_transition("confirmar la demo")

    def on_demo_reverted(self) -> None:
        """La demo confirmada se reabrió o eliminó (por defecto no cambia el estado)."""

    # --- Acciones del admin ---
    def mark_awaiting_demo(self) -> None:
        self.raise_invalid_transition("marcar como 'esperando demo'")

    def resume_live(self, now) -> None:
        self.raise_invalid_transition("volver a 'en juego'")

    def check_can_upload_demo(self) -> None:
        self.raise_invalid_transition("subir una demo")

    def reschedule(self, new_time, now) -> None:
        self.match.scheduled_time = new_time
        self.sync_with_clock(now)

    def raise_invalid_transition(self, action: str):
        raise HTTPException(
            status_code=400,
            detail=f"No se puede {action}: el partido está '{self.label}'"
        )

class BaseTransferState(ABC):
    def __init__(self, context):
        self.context = context

    @property
    def db(self) -> AsyncSession:
        return self.context.db

    @property
    def offer(self) -> TransferOffer:
        return self.context.offer

    @abstractmethod
    async def process_transition(self, new_status: str, current_user: Any, **kwargs):
        """Processes the state transition based on the requested new_status."""
        pass

    def raise_invalid_transition(self, new_status: str):
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid transition from {self.offer.status.value} to {new_status}"
        )
