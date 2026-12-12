"""
Servicio de parseo de demos de CS2 con awpy 2.x (DataFrames de Polars).

Reglas importantes:
- Los bandos CT/T se intercambian en el medio tiempo (y en overtime), así que los
  jugadores NO se agrupan por bando: se agrupan por equipo real, siguiendo a los
  jugadores ronda a ronda.
- El SteamID se usa SOLO en memoria como clave temporal para unir las stats de un mismo
  jugador (por si cambia de nombre). Nunca sale de este módulo: el resultado solo
  contiene el nombre del parse.
"""
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional

import polars as pl

logger = logging.getLogger(__name__)

CT = "ct"
T = "t"
GROUP_KEYS = ("A", "B")


class DemoParseError(Exception):
    """Error controlado durante el parseo (mensaje apto para mostrar al admin)."""


@dataclass
class ParsedPlayer:
    name: str
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    headshot_kills: int = 0
    damage: int = 0
    rounds_played: int = 0
    adr: float = 0.0
    hs_pct: float = 0.0
    kast: Optional[float] = None
    rating: Optional[float] = None
    weapon_kills: dict[str, int] = field(default_factory=dict)  # {"ak47": 12, "awp": 3, ...}


@dataclass
class ParsedGroup:
    key: str
    starting_side: Optional[str] = None
    clan_name: Optional[str] = None
    rounds_won: int = 0
    players: list[ParsedPlayer] = field(default_factory=list)


@dataclass
class DemoParseResult:
    map_name: Optional[str]
    total_rounds: int
    groups: list[ParsedGroup]


def _other(group: str) -> str:
    return "B" if group == "A" else "A"


def _player_key(steamid, name) -> Optional[str]:
    """Clave interna temporal. Los bots tienen steamid 0, así que se distinguen por nombre."""
    if steamid is None and not name:
        return None
    sid = str(steamid) if steamid is not None else "0"
    if sid in ("0", ""):
        return f"bot:{name}"
    return sid


def normalize_weapon(weapon) -> Optional[str]:
    """'weapon_ak47' / 'AK47' -> 'ak47'. None si la kill no tiene arma (p. ej. caída o bomba sin nombre)."""
    if not weapon:
        return None
    name = str(weapon).strip().lower().removeprefix("weapon_")
    # Todos los cuchillos (skins incluidas: knife_karambit, bayonet...) cuentan como uno solo
    if name.startswith("knife") or name == "bayonet":
        return "knife"
    return name or None


def _rows(df: Optional[pl.DataFrame], cols: list[str]) -> list[dict]:
    if df is None or df.is_empty():
        return []
    present = [c for c in cols if c in df.columns]
    return df.select(present).to_dicts()


def build_result(
    ticks: pl.DataFrame,
    kills: Optional[pl.DataFrame],
    damages: Optional[pl.DataFrame],
    rounds: Optional[pl.DataFrame],
    map_name: Optional[str] = None,
    extra_stats: Optional[dict[str, dict]] = None,
) -> DemoParseResult:
    """
    Construye el resultado a partir de los DataFrames de awpy. Es una función pura
    (no lee el archivo), así se puede testear con DataFrames armados a mano.

    ticks: columnas name, steamid, side, round_num (y opcional team_clan_name).
    kills: attacker_/victim_/assister_ (name, steamid, side), headshot, weapon.
    damages: attacker_/victim_ (name, steamid, side), dmg_health_real.
    rounds: round_num, winner ("ct"/"t").
    extra_stats: {clave_interna: {"kast": float, "rating": float}} (opcional).
    """
    if ticks is None or ticks.is_empty():
        raise DemoParseError("La demo no contiene ticks de juego válidos (¿demo vacía o solo warmup?).")

    # --- 1) Lado de cada jugador en cada ronda ---
    side_by_round: dict[int, dict[str, str]] = defaultdict(dict)
    name_counter: dict[str, Counter] = defaultdict(Counter)
    clan_by_player_round: dict[tuple[str, int], str] = {}

    for row in _rows(ticks, ["name", "steamid", "side", "round_num", "team_clan_name"]):
        key = _player_key(row.get("steamid"), row.get("name"))
        side = row.get("side")
        rnd = row.get("round_num")
        if key is None or side not in (CT, T) or rnd is None:
            continue
        side_by_round[int(rnd)][key] = side
        if row.get("name"):
            name_counter[key][row["name"]] += 1
        clan = row.get("team_clan_name")
        if clan:
            clan_by_player_round[(key, int(rnd))] = clan

    if not side_by_round:
        raise DemoParseError("No se pudieron detectar jugadores en la demo.")

    # --- 2) Seguir a los equipos ronda a ronda (independiente del cambio de lado) ---
    group_of: dict[str, str] = {}
    ct_group_by_round: dict[int, str] = {}
    prev_ct_group = "A"
    for rnd in sorted(side_by_round):
        sides = side_by_round[rnd]
        votes: Counter = Counter()
        for key, side in sides.items():
            if key in group_of:
                votes[group_of[key] if side == CT else _other(group_of[key])] += 1
        ct_group = votes.most_common(1)[0][0] if votes else prev_ct_group
        ct_group_by_round[rnd] = ct_group
        prev_ct_group = ct_group
        for key, side in sides.items():
            if key not in group_of:
                group_of[key] = ct_group if side == CT else _other(ct_group)

    # Grupo definitivo de cada jugador = mayoría sobre todas sus rondas
    final_group: dict[str, str] = {}
    rounds_played: Counter = Counter()
    group_votes: dict[str, Counter] = defaultdict(Counter)
    for rnd, sides in side_by_round.items():
        ct_group = ct_group_by_round[rnd]
        for key, side in sides.items():
            group_votes[key][ct_group if side == CT else _other(ct_group)] += 1
            rounds_played[key] += 1
    for key, votes in group_votes.items():
        final_group[key] = votes.most_common(1)[0][0]

    # --- 3) Stats por jugador ---
    stats: dict[str, ParsedPlayer] = {}
    for key in final_group:
        name = name_counter[key].most_common(1)[0][0] if name_counter[key] else key.removeprefix("bot:")
        stats[key] = ParsedPlayer(name=name, rounds_played=rounds_played[key])

    kill_cols = [
        "attacker_name", "attacker_steamid", "attacker_side",
        "victim_name", "victim_steamid", "victim_side",
        "assister_name", "assister_steamid", "assister_side", "headshot", "weapon",
    ]
    for row in _rows(kills, kill_cols):
        victim = _player_key(row.get("victim_steamid"), row.get("victim_name"))
        attacker = _player_key(row.get("attacker_steamid"), row.get("attacker_name")) if row.get("attacker_name") else None
        assister = _player_key(row.get("assister_steamid"), row.get("assister_name")) if row.get("assister_name") else None

        if victim in stats:
            stats[victim].deaths += 1
        enemy_kill = (
            attacker is not None and attacker != victim
            and row.get("attacker_side") != row.get("victim_side")
        )
        if enemy_kill and attacker in stats:
            stats[attacker].kills += 1
            if row.get("headshot"):
                stats[attacker].headshot_kills += 1
            weapon = normalize_weapon(row.get("weapon"))
            if weapon:
                wk = stats[attacker].weapon_kills
                wk[weapon] = wk.get(weapon, 0) + 1
        if assister in stats and row.get("assister_side") != row.get("victim_side"):
            stats[assister].assists += 1

    dmg_cols = ["attacker_name", "attacker_steamid", "attacker_side", "victim_side", "dmg_health_real"]
    for row in _rows(damages, dmg_cols):
        if not row.get("attacker_name"):
            continue
        attacker = _player_key(row.get("attacker_steamid"), row.get("attacker_name"))
        if attacker in stats and row.get("attacker_side") != row.get("victim_side"):
            stats[attacker].damage += int(row.get("dmg_health_real") or 0)

    for key, p in stats.items():
        p.adr = round(p.damage / p.rounds_played, 1) if p.rounds_played else 0.0
        p.hs_pct = round(100.0 * p.headshot_kills / p.kills, 1) if p.kills else 0.0
        extra = (extra_stats or {}).get(key) or {}
        p.kast = extra.get("kast")
        p.rating = extra.get("rating")

    # --- 4) Grupos: rondas ganadas, nombre de clan, bando inicial ---
    first_round = min(side_by_round)
    groups = {k: ParsedGroup(key=k) for k in GROUP_KEYS}
    groups[ct_group_by_round[first_round]].starting_side = CT
    groups[_other(ct_group_by_round[first_round])].starting_side = T

    for row in _rows(rounds, ["round_num", "winner"]):
        rnd, winner = row.get("round_num"), row.get("winner")
        if rnd is None or winner not in (CT, T) or int(rnd) not in ct_group_by_round:
            continue
        ct_group = ct_group_by_round[int(rnd)]
        groups[ct_group if winner == CT else _other(ct_group)].rounds_won += 1

    clan_votes: dict[str, Counter] = defaultdict(Counter)
    for (key, _rnd), clan in clan_by_player_round.items():
        if key in final_group:
            clan_votes[final_group[key]][clan] += 1
    for gkey, votes in clan_votes.items():
        groups[gkey].clan_name = votes.most_common(1)[0][0]

    for key, gkey in final_group.items():
        groups[gkey].players.append(stats[key])
    for g in groups.values():
        g.players.sort(key=lambda p: (-p.kills, p.name.lower()))

    total_rounds = len(ct_group_by_round)
    return DemoParseResult(map_name=map_name, total_rounds=total_rounds, groups=[groups["A"], groups["B"]])


def _extra_stats(demo) -> dict[str, dict]:
    """KAST y rating de awpy.stats; si fallan no se bloquea el parseo (son opcionales)."""
    extra: dict[str, dict] = defaultdict(dict)
    try:
        from awpy.stats import kast, rating
    except ImportError:
        return {}
    for fn, col in ((kast, "kast"), (rating, "rating")):
        try:
            df = fn(demo)
            if "side" in df.columns:
                df = df.filter(pl.col("side") == "all")
            for row in df.select(["name", "steamid", col]).to_dicts():
                key = _player_key(row.get("steamid"), row.get("name"))
                if key and row.get(col) is not None:
                    extra[key][col] = round(float(row[col]), 2)
        except Exception as e:  # noqa: BLE001 - stats opcionales
            logger.warning(f"No se pudo calcular {col} con awpy: {e}")
    return extra


def parse_demo(file_path: str) -> DemoParseResult:
    """
    Parsea una demo .dem (sincrónico, pensado para correr en un thread aparte).
    """
    try:
        from awpy import Demo
    except ImportError as e:
        raise DemoParseError("awpy no está instalado en el servidor.") from e

    logger.info(f"Comenzando a parsear la demo: {file_path}")
    try:
        demo = Demo(file_path)
        try:
            demo.parse(player_props=["team_clan_name"])
        except Exception:
            logger.warning("No se pudo parsear team_clan_name, reintentando sin esa prop.")
            demo = Demo(file_path)
            demo.parse()
    except Exception as e:
        raise DemoParseError(f"No se pudo leer la demo: {e}") from e

    map_name = (demo.header or {}).get("map_name")

    def _safe(attr):
        try:
            return getattr(demo, attr)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"La demo no tiene '{attr}': {e}")
            return None

    result = build_result(
        ticks=demo.ticks,
        kills=_safe("kills"),
        damages=_safe("damages"),
        rounds=_safe("rounds"),
        map_name=map_name,
        extra_stats=_extra_stats(demo),
    )
    logger.info(
        f"Parseo finalizado: {result.total_rounds} rondas, "
        f"{sum(len(g.players) for g in result.groups)} jugadores."
    )
    return result
