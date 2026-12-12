"""
Completa las kills por arma de las demos que se cargaron antes de que existiera ese dato.

Vuelve a parsear cada demo guardada en DEMO_STORAGE_DIR (solo la lee, no la modifica) y
rellena weapon_kills en demo_parsed_players y en match_player_stats. Solo toca filas que
todavía no tienen el dato, así que se puede correr más de una vez.

Uso (desde backend/):  .\\venv\\Scripts\\python scripts\\backfill_weapon_kills.py
"""
import asyncio
import logging
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.db.database import SessionLocal, engine
import app.models.audit  # noqa: F401 - registra todos los modelos para las relaciones
import app.models.esports  # noqa: F401
import app.models.users  # noqa: F401
from app.models.matches import DemoImport, DemoParsedGroup, DemoParsedPlayer, MatchPlayerStat
from app.services.demo_parser import DemoParseError, parse_demo

engine.echo = False
logging.disable(logging.WARNING)


async def backfill() -> None:
    async with SessionLocal() as db:
        imports = (await db.execute(
            select(DemoImport).options(
                selectinload(DemoImport.groups)
                .selectinload(DemoParsedGroup.players)
                .selectinload(DemoParsedPlayer.assignment)
            )
        )).scalars().all()

        for demo_import in imports:
            players = [p for g in demo_import.groups for p in g.players]
            pending = [p for p in players if p.weapon_kills is None]
            if not pending:
                continue
            label = f"Demo #{demo_import.id} (partido #{demo_import.match_id})"
            if not os.path.isfile(demo_import.file_path):
                print(f"{label}: el archivo ya no existe, se saltea")
                continue

            print(f"{label}: parseando {demo_import.original_filename or demo_import.file_path}...")
            try:
                result = await asyncio.to_thread(parse_demo, demo_import.file_path)
            except DemoParseError as e:
                print(f"{label}: no se pudo parsear ({e}), se saltea")
                continue

            parsed = {(g.key, p.name[:100]): p.weapon_kills for g in result.groups for p in g.players}
            group_key = {g.id: g.group_key for g in demo_import.groups}
            stats = (await db.execute(
                select(MatchPlayerStat).where(MatchPlayerStat.demo_import_id == demo_import.id)
            )).scalars().all()
            stat_by_pro = {s.pro_id: s for s in stats}

            updated = 0
            for p in pending:
                weapon_kills = parsed.get((group_key[p.group_id], p.parsed_name))
                if weapon_kills is None:
                    print(f"  - {p.parsed_name}: no aparece en el nuevo parseo, se saltea")
                    continue
                p.weapon_kills = weapon_kills
                updated += 1
                pro_id = p.assignment.pro_id if p.assignment else None
                stat = stat_by_pro.get(pro_id) if pro_id else None
                if stat is not None and stat.weapon_kills is None:
                    stat.weapon_kills = weapon_kills
            await db.commit()
            print(f"{label}: {updated} jugadores actualizados")

    print("Listo.")


if __name__ == "__main__":
    asyncio.run(backfill())
