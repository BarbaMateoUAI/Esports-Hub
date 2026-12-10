"""
Aplica las transiciones de estado que dependen de la hora (próximo -> en juego).
No hay un scheduler: se evalúa de forma perezosa antes de leer partidos, así el estado
guardado siempre coincide con la hora actual cuando alguien lo consulta.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.matches import Match, MatchStatus
from app.services.states.context import MatchContext


def now() -> datetime:
    # scheduled_time se guarda como hora local sin zona (viene de <input type="datetime-local">)
    return datetime.now()


async def sync_time_based_statuses(db: AsyncSession, match_id: Optional[int] = None) -> None:
    query = select(Match).where(Match.status.in_([MatchStatus.UPCOMING, MatchStatus.LIVE]))
    if match_id is not None:
        query = query.where(Match.id == match_id)
    current = now()
    changed = False
    for match in (await db.execute(query)).scalars().all():
        changed |= MatchContext(match).sync_with_clock(current)
    if changed:
        await db.commit()
