"""
Estados de un partido (patrón State).

    PRÓXIMO ──(llega la hora)──▶ EN JUEGO ──(admin)──▶ ESPERANDO DEMO
       ▲                            │  ▲                    │
       └──(se reprograma a futuro)──┘  └──────(admin)───────┘
                                    │                       │
                                    └──(demo confirmada)──▶ TERMINADO
                                                            │
                     ESPERANDO DEMO ◀──(demo reabierta/eliminada)

- PRÓXIMO y EN JUEGO dependen solo de la hora programada.
- ESPERANDO DEMO lo marca el admin: el partido terminó pero falta cargar la demo.
- TERMINADO se alcanza únicamente al confirmar las estadísticas de la demo.
"""
from app.models.matches import MatchStatus
from app.services.states.base import BaseMatchState


class UpcomingMatchState(BaseMatchState):
    label = "próximo"

    def sync_with_clock(self, now) -> None:
        if self.match.scheduled_time is not None and self.match.scheduled_time <= now:
            self.set_status(MatchStatus.LIVE)


class LiveMatchState(BaseMatchState):
    label = "en juego"

    def sync_with_clock(self, now) -> None:
        # Si el admin lo reprogramó para más adelante, vuelve a estar próximo
        if self.match.scheduled_time is not None and self.match.scheduled_time > now:
            self.set_status(MatchStatus.UPCOMING)

    def mark_awaiting_demo(self) -> None:
        self.set_status(MatchStatus.AWAITING_DEMO)

    def check_can_upload_demo(self) -> None:
        pass

    def on_demo_confirmed(self) -> None:
        self.set_status(MatchStatus.FINISHED)


class AwaitingDemoMatchState(BaseMatchState):
    label = "esperando demo"

    def resume_live(self, now) -> None:
        # Vuelve a depender de la hora (en juego, o próximo si se había adelantado por error)
        self.set_status(MatchStatus.LIVE)
        self.context.refresh()
        self.context.state.sync_with_clock(now)

    def check_can_upload_demo(self) -> None:
        pass

    def on_demo_confirmed(self) -> None:
        self.set_status(MatchStatus.FINISHED)

    def reschedule(self, new_time, now) -> None:
        self.raise_invalid_transition("reprogramar el partido")


class FinishedMatchState(BaseMatchState):
    label = "terminado"

    def on_demo_reverted(self) -> None:
        self.set_status(MatchStatus.AWAITING_DEMO)

    def check_can_upload_demo(self) -> None:
        self.raise_invalid_transition("subir otra demo (reabrí o eliminá la actual)")

    def reschedule(self, new_time, now) -> None:
        self.raise_invalid_transition("reprogramar el partido")
