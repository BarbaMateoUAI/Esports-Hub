"""
Carga jugadores genéricos (datos falsos) con contrato ACTIVO para completar planteles de 5.
Es idempotente: si el email ya existe, no lo vuelve a crear.

Uso (desde backend/):  .\\venv\\Scripts\\python.exe scripts/seed_generic_players.py
"""
import asyncio
import datetime
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dateutil.relativedelta import relativedelta
from sqlalchemy.future import select

from app.crud.user import create_user_with_pro_profile, get_user_by_email
from app.db.database import SessionLocal
from app.models.esports import Contract, ContractState, Team
from app.models.users import CS2Role, ProProfile
from app.schemas.user import ProProfileCreate, UserCreate

# Contraseña de prueba para estos usuarios genéricos (solo entorno local)
TEST_PASSWORD = "jugador123"

PLAYERS = [
    # (equipo, email, nickname, nombre completo, país, roles)
    ("Vitality", "vit.generic1@esportshub.com", "VitGeneric1", "Jugador Generico Uno", "FRA", [CS2Role.AWP]),
    ("Vitality", "vit.generic2@esportshub.com", "VitGeneric2", "Jugador Generico Dos", "FRA", [CS2Role.SUPPORT]),
    ("9z", "9z.generic1@esportshub.com", "NineGeneric1", "Jugador Generico Tres", "ARG", [CS2Role.LURKER]),
]


async def seed():
    async with SessionLocal() as db:
        for team_name, email, nickname, full_name, country, roles in PLAYERS:
            team = (await db.execute(select(Team).where(Team.name == team_name))).scalars().first()
            if not team:
                print(f"[skip] No existe el equipo '{team_name}'")
                continue

            if await get_user_by_email(db, email):
                print(f"[skip] {nickname} ya existe")
                continue

            user = await create_user_with_pro_profile(
                db,
                UserCreate(email=email, password=TEST_PASSWORD),
                ProProfileCreate(
                    full_name=full_name, nickname=nickname, country=country,
                    birth_date=datetime.date(2000, 1, 1), roles_in_game=roles,
                ),
            )
            pro = (await db.execute(select(ProProfile).where(ProProfile.user_id == user.id))).scalars().first()

            start = datetime.datetime.now()
            db.add(Contract(
                team_id=team.id, pro_id=pro.id, salary=5000, duration_months=12, buyout_clause=None,
                start_date=start, end_date=start + relativedelta(months=12), status=ContractState.ACTIVE,
            ))
            await db.commit()
            print(f"[ok] {nickname} creado con contrato activo en {team_name}")


if __name__ == "__main__":
    asyncio.run(seed())
