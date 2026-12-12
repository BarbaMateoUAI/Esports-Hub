"""
Procesamiento en segundo plano de las demos subidas.
Corre fuera de la request HTTP (BackgroundTasks de FastAPI) y el parseo pesado
se ejecuta en un thread aparte para no bloquear el event loop.
"""
import asyncio
import logging

from sqlalchemy import update
from sqlalchemy.future import select

from app.db.database import SessionLocal
from app.models.matches import DemoImport, DemoImportStatus, DemoParsedGroup, DemoParsedPlayer
from app.services.demo_parser import DemoParseError, parse_demo

logger = logging.getLogger(__name__)


async def process_demo_import(import_id: int) -> None:
    async with SessionLocal() as db:
        demo_import = (await db.execute(select(DemoImport).where(DemoImport.id == import_id))).scalars().first()
        if demo_import is None:
            return
        file_path = demo_import.file_path

    try:
        result = await asyncio.to_thread(parse_demo, file_path)
    except DemoParseError as e:
        await _set_error(import_id, str(e))
        return
    except Exception as e:  # noqa: BLE001
        logger.exception("Error inesperado parseando la demo %s", import_id)
        await _set_error(import_id, f"Error inesperado al parsear la demo: {e}")
        return

    if sum(len(g.players) for g in result.groups) == 0:
        await _set_error(import_id, "No se detectaron jugadores en la demo.")
        return

    async with SessionLocal() as db:
        demo_import = (await db.execute(select(DemoImport).where(DemoImport.id == import_id))).scalars().first()
        if demo_import is None or demo_import.status != DemoImportStatus.PROCESSING:
            return  # fue eliminada mientras se procesaba

        for g in result.groups:
            group = DemoParsedGroup(
                demo_import_id=import_id,
                group_key=g.key,
                clan_name=(g.clan_name or None) and g.clan_name[:100],
                starting_side=g.starting_side,
                rounds_won=g.rounds_won,
            )
            db.add(group)
            await db.flush()
            for p in g.players:
                db.add(DemoParsedPlayer(
                    group_id=group.id,
                    parsed_name=p.name[:100],
                    kills=p.kills,
                    deaths=p.deaths,
                    assists=p.assists,
                    headshot_kills=p.headshot_kills,
                    damage=p.damage,
                    rounds_played=p.rounds_played,
                    adr=p.adr,
                    hs_pct=p.hs_pct,
                    kast=p.kast,
                    rating=p.rating,
                    weapon_kills=p.weapon_kills,
                ))

        demo_import.demo_map_name = (result.map_name or None) and result.map_name[:50]
        demo_import.total_rounds = result.total_rounds
        demo_import.status = DemoImportStatus.PENDING_VALIDATION
        demo_import.error_message = None
        await db.commit()
    logger.info("Demo %s lista para validación", import_id)


async def _set_error(import_id: int, message: str) -> None:
    async with SessionLocal() as db:
        await db.execute(
            update(DemoImport)
            .where(DemoImport.id == import_id)
            .values(status=DemoImportStatus.ERROR, error_message=message[:2000])
        )
        await db.commit()


async def mark_stale_imports() -> None:
    """Al iniciar el servidor, una demo en PROCESSING quedó trabada (el proceso se reinició)."""
    async with SessionLocal() as db:
        await db.execute(
            update(DemoImport)
            .where(DemoImport.status == DemoImportStatus.PROCESSING)
            .values(
                status=DemoImportStatus.ERROR,
                error_message="El servidor se reinició mientras se procesaba la demo. Eliminala y volvé a subirla.",
            )
        )
        await db.commit()
