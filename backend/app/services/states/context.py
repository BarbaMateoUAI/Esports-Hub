from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from app.models.esports import Contract, TransferOffer, ContractState, TransferOfferState

from app.services.states.contract_states import (
    PendingContractState,
    ActiveContractState,
    FinishedContractState,
    RejectedContractState,
    CounterOfferContractState
)

from app.services.states.transfer_states import (
    PendingTransferState,
    AcceptedTransferState,
    RejectedTransferState,
    NegotiatingTransferState
)

class ContractContext:
    def __init__(self, contract: Contract, db: AsyncSession):
        self.contract = contract
        self.db = db
        self.state = self._get_state_instance()

    def _get_state_instance(self):
        status = self.contract.status
        if status == ContractState.PENDING:
            return PendingContractState(self)
        elif status == ContractState.ACTIVE:
            return ActiveContractState(self)
        elif status == ContractState.FINISHED:
            return FinishedContractState(self)
        elif status == ContractState.REJECTED:
            return RejectedContractState(self)
        elif status == ContractState.COUNTER_OFFER:
            return CounterOfferContractState(self)
        else:
            raise HTTPException(status_code=500, detail="Unknown contract state")

    async def transition_to(self, new_status: ContractState, current_user, **kwargs):
        await self.state.process_transition(new_status, current_user, **kwargs)
        self.state = self._get_state_instance()

class MatchContext:
    """
    Contexto del patrón State para partidos. Delega cada evento en el estado actual
    y vuelve a resolver el estado después de cada transición.
    """
    def __init__(self, match):
        self.match = match
        self.state = self._get_state_instance()

    def _get_state_instance(self):
        from app.models.matches import MatchStatus
        from app.services.states.match_states import (
            UpcomingMatchState, LiveMatchState, AwaitingDemoMatchState, FinishedMatchState,
        )
        states = {
            MatchStatus.UPCOMING: UpcomingMatchState,
            MatchStatus.LIVE: LiveMatchState,
            MatchStatus.AWAITING_DEMO: AwaitingDemoMatchState,
            MatchStatus.FINISHED: FinishedMatchState,
        }
        state_cls = states.get(self.match.status)
        if state_cls is None:
            raise HTTPException(status_code=500, detail="Unknown match state")
        return state_cls(self)

    def refresh(self):
        self.state = self._get_state_instance()

    def _run(self, action, *args) -> bool:
        """Ejecuta el evento y devuelve True si cambió el estado."""
        before = self.match.status
        action(*args)
        self.refresh()
        return self.match.status != before

    def sync_with_clock(self, now) -> bool:
        return self._run(self.state.sync_with_clock, now)

    def mark_awaiting_demo(self) -> bool:
        return self._run(self.state.mark_awaiting_demo)

    def resume_live(self, now) -> bool:
        return self._run(self.state.resume_live, now)

    def check_can_upload_demo(self) -> None:
        self.state.check_can_upload_demo()

    def on_demo_confirmed(self) -> bool:
        return self._run(self.state.on_demo_confirmed)

    def on_demo_reverted(self) -> bool:
        return self._run(self.state.on_demo_reverted)

    def reschedule(self, new_time, now) -> bool:
        return self._run(self.state.reschedule, new_time, now)

class TransferOfferContext:
    def __init__(self, offer: TransferOffer, db: AsyncSession):
        self.offer = offer
        self.db = db
        self.state = self._get_state_instance()

    def _get_state_instance(self):
        status = self.offer.status
        if status == TransferOfferState.PENDING:
            return PendingTransferState(self)
        elif status == TransferOfferState.ACCEPTED:
            return AcceptedTransferState(self)
        elif status == TransferOfferState.REJECTED:
            return RejectedTransferState(self)
        elif status == TransferOfferState.NEGOTIATING:
            return NegotiatingTransferState(self)
        else:
            raise HTTPException(status_code=500, detail="Unknown transfer offer state")

    async def transition_to(self, new_status: TransferOfferState, current_user, **kwargs):
        await self.state.process_transition(new_status, current_user, **kwargs)
        self.state = self._get_state_instance()
