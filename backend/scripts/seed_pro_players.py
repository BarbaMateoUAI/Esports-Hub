"""
Carga jugadores profesionales reales (rosters a diciembre de 2026) con contrato ACTIVO
para completar los planteles de FaZe Clan y NaVi hasta 5 jugadores.
Es idempotente: si el email ya existe, no lo vuelve a crear.

Uso (desde backend/):  .\\venv\\Scripts\\python.exe scripts/seed_pro_players.py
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

# Contraseña de prueba para estos usuarios (solo entorno local)
TEST_PASSWORD = "jugador123"

PLAYERS = [
    # (equipo, email, nickname, nombre completo, país, nacimiento, roles)
    ("NaVi", "aleksib@esportshub.com", "Aleksib", "Aleksi Virolainen", "FIN", datetime.date(1997, 3, 30), [CS2Role.IGL]),
    ("NaVi", "b1t@esportshub.com", "b1t", "Valerii Vakhovskyi", "UKR", datetime.date(2003, 1, 5), [CS2Role.ENTRY]),
    ("NaVi", "w0nderful@esportshub.com", "w0nderful", "Ihor Zhdanov", "UKR", datetime.date(2004, 12, 14), [CS2Role.AWP]),
    ("Faze Clan", "frozen@esportshub.com", "frozen", "David Cernansky", "SVK", datetime.date(2002, 7, 18), [CS2Role.SUPPORT]),
    ("Faze Clan", "twistzz@esportshub.com", "Twistzz", "Russel Van Dulken", "CAN", datetime.date(1999, 11, 14), [CS2Role.LURKER]),
    ("Faze Clan", "jcobbb@esportshub.com", "jcobbb", "Jakub Pietruszewski", "POL", datetime.date(2004, 1, 27), [CS2Role.ENTRY]),
]


async def seed():
    async with SessionLocal() as db:
        for team_name, email, nickname, full_name, country, birth_date, roles in PLAYERS:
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
                    birth_date=birth_date, roles_in_game=roles,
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
