"""
Validaciones y sugerencias para la asignación manual de stats de una demo.
Funciones puras (sin DB) para poder testearlas fácilmente.
"""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

EXPECTED_PLAYERS_PER_GROUP = 5
FUZZY_THRESHOLD = 0.85


@dataclass
class GroupInput:
    group_id: int
    group_key: str
    team_id: Optional[int]
    player_count: int


@dataclass
class PlayerInput:
    parsed_player_id: int
    group_id: int
    parsed_name: str
    pro_id: Optional[int] = None
    ignored: bool = False


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_assignment(
    groups: list[GroupInput],
    players: list[PlayerInput],
    match_team_ids: tuple[int, int],
    lineup_by_team: dict[int, set[int]],
    pro_names: Optional[dict[int, str]] = None,
) -> ValidationResult:
    res = ValidationResult()
    pro_names = pro_names or {}
    team_by_group: dict[int, Optional[int]] = {g.group_id: g.team_id for g in groups}

    # --- Equipos ---
    assigned_teams = [g.team_id for g in groups if g.team_id is not None]
    for g in groups:
        if g.team_id is None:
            res.errors.append(f"El grupo {g.group_key} no tiene un equipo asignado.")
        elif g.team_id not in match_team_ids:
            res.errors.append(f"El grupo {g.group_key} está asignado a un equipo que no juega este partido.")
    if len(assigned_teams) != len(set(assigned_teams)):
        res.errors.append("Los dos grupos no pueden asignarse al mismo equipo.")

    # --- Jugadores ---
    seen_pros: dict[int, str] = {}
    for p in players:
        if p.ignored and p.pro_id is not None:
            res.errors.append(f"'{p.parsed_name}' no puede estar asignado e ignorado a la vez.")
            continue
        if not p.ignored and p.pro_id is None:
            res.errors.append(f"'{p.parsed_name}' debe asignarse a un jugador o marcarse como 'ignorar'.")
            continue
        if p.ignored:
            continue

        team_id = team_by_group.get(p.group_id)
        if team_id is not None and p.pro_id not in lineup_by_team.get(team_id, set()):
            res.errors.append(
                f"'{p.parsed_name}' está asignado a un jugador que no está en la alineación de su equipo."
            )
        if p.pro_id in seen_pros:
            label = pro_names.get(p.pro_id, f"#{p.pro_id}")
            res.errors.append(
                f"El jugador {label} está asignado a '{seen_pros[p.pro_id]}' y a '{p.parsed_name}'."
            )
        else:
            seen_pros[p.pro_id] = p.parsed_name

    # --- Advertencias (no bloquean) ---
    for g in groups:
        if g.player_count != EXPECTED_PLAYERS_PER_GROUP:
            res.warnings.append(
                f"El grupo {g.group_key} tiene {g.player_count} jugadores detectados (se esperaban {EXPECTED_PLAYERS_PER_GROUP})."
            )
    return res


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def name_similarity(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def suggest_matches(
    parsed_names: dict[int, str],
    candidates: dict[int, str],
    threshold: float = FUZZY_THRESHOLD,
) -> dict[int, int]:
    """
    parsed_names: {parsed_player_id: nombre del parse}
    candidates: {pro_id: nickname}
    Devuelve {parsed_player_id: pro_id} para coincidencias exactas o casi exactas
    (sin distinguir mayúsculas). Cada jugador web se sugiere a lo sumo una vez.
    """
    scored = []
    for pid, pname in parsed_names.items():
        for pro_id, nick in candidates.items():
            score = name_similarity(pname, nick)
            if score >= threshold:
                scored.append((score, pid, pro_id))
    scored.sort(key=lambda s: -s[0])

    result: dict[int, int] = {}
    used: set[int] = set()
    for _score, pid, pro_id in scored:
        if pid in result or pro_id in used:
            continue
        result[pid] = pro_id
        used.add(pro_id)
    return result
