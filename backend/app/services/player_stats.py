"""
Cálculos del perfil público de un jugador (funciones puras, sin DB).
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

# Dos contratos seguidos con el mismo equipo (p. ej. una renegociación) se muestran como un único período
MERGE_GAP = timedelta(days=1)


@dataclass
class Period:
    team_id: int
    start: Optional[datetime]
    end: Optional[datetime]  # None = vigente


def build_team_periods(contracts: list[Period], now: datetime) -> list[Period]:
    """Ordena los contratos y une los consecutivos del mismo equipo. Devuelve del más reciente al más antiguo."""
    items = sorted(contracts, key=lambda p: p.start or datetime.min)
    merged: list[Period] = []
    for p in items:
        last = merged[-1] if merged else None
        if (
            last is not None and last.team_id == p.team_id
            and (last.end is None or p.start is None or p.start <= last.end + MERGE_GAP)
        ):
            if last.end is not None and (p.end is None or p.end > last.end):
                last.end = p.end
            continue
        merged.append(Period(team_id=p.team_id, start=p.start, end=p.end))
    return list(reversed(merged))


def period_days(p: Period, now: datetime) -> int:
    if p.start is None:
        return 0
    end = p.end or now
    return max(0, (end - p.start).days)


def age_from_birth_date(birth: Optional[date], today: date) -> Optional[int]:
    if birth is None:
        return None
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


@dataclass
class StatRow:
    kills: int
    deaths: int
    assists: int
    damage: Optional[int]
    headshot_kills: Optional[int]
    adr: Optional[float]
    kast: Optional[float]
    rating: Optional[float]
    rounds: Optional[int]  # rondas totales del partido (si se conocen)


def compute_totals(rows: list[StatRow]) -> dict:
    """Totales de carrera. ADR y HS% se ponderan (no son promedios simples de cada partido)."""
    kills = sum(r.kills for r in rows)
    deaths = sum(r.deaths for r in rows)
    assists = sum(r.assists for r in rows)

    # ADR ponderado por rondas; si un partido no tiene rondas, se usa su ADR como respaldo
    dmg_rows = [r for r in rows if r.damage is not None and r.rounds]
    if dmg_rows:
        adr = round(sum(r.damage for r in dmg_rows) / sum(r.rounds for r in dmg_rows), 1)
    else:
        adr_values = [r.adr for r in rows if r.adr is not None]
        adr = round(sum(adr_values) / len(adr_values), 1) if adr_values else None

    hs_rows = [r for r in rows if r.headshot_kills is not None]
    hs_kills = sum(r.kills for r in hs_rows)
    hs_pct = round(100 * sum(r.headshot_kills for r in hs_rows) / hs_kills, 1) if hs_kills else None

    kast_values = [r.kast for r in rows if r.kast is not None]
    # rating = 0 significa "no calculado" (la columna no admite nulos)
    rating_values = [r.rating for r in rows if r.rating]

    return {
        "matches_with_stats": len(rows),
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "kd": round(kills / deaths, 2) if deaths else (float(kills) if kills else None),
        "adr": adr,
        "hs_pct": hs_pct,
        "kast": round(sum(kast_values) / len(kast_values), 1) if kast_values else None,
        "rating": round(sum(rating_values) / len(rating_values), 2) if rating_values else None,
    }


def aggregate_weapon_kills(per_match: list[Optional[dict]]) -> list[dict]:
    """
    Suma las kills por arma de varios partidos. Los partidos sin el dato (None) se ignoran.
    Devuelve [{"weapon": "ak47", "kills": 30}, ...] de mayor a menor.
    """
    totals: dict[str, int] = {}
    for wk in per_match:
        for weapon, kills in (wk or {}).items():
            if kills:
                totals[weapon] = totals.get(weapon, 0) + int(kills)
    return [
        {"weapon": w, "kills": k}
        for w, k in sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    ]


def match_result(team_score: Optional[int], opponent_score: Optional[int]) -> Optional[str]:
    if team_score is None or opponent_score is None:
        return None
    if team_score > opponent_score:
        return "W"
    if team_score < opponent_score:
        return "L"
    return "D"
