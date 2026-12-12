"""
Tests del servicio de parseo usando DataFrames armados a mano (formato de awpy 2.x).
No requieren un archivo .dem real.
"""
import dataclasses

import polars as pl
import pytest

from app.services.demo_parser import DemoParseError, build_result

TEAM1 = [("76561198000000001", "alpha"), ("76561198000000002", "bravo"), ("76561198000000003", "charlie"),
         ("76561198000000004", "delta"), ("76561198000000005", "echo")]
TEAM2 = [("76561198000000011", "foxtrot"), ("76561198000000012", "golf"), ("76561198000000013", "hotel"),
         ("76561198000000014", "india"), ("76561198000000015", "juliet")]


def _ticks(rounds=24, halftime=12, rename=None):
    rows = []
    for r in range(1, rounds + 1):
        s1, s2 = ("ct", "t") if r <= halftime else ("t", "ct")
        for sid, name in TEAM1:
            if rename and sid == rename[0] and r > rename[1]:
                name = rename[2]
            rows.append(dict(name=name, steamid=sid, side=s1, round_num=r, team_clan_name="Team One"))
        for sid, name in TEAM2:
            rows.append(dict(name=name, steamid=sid, side=s2, round_num=r, team_clan_name="Team Two"))
    return pl.DataFrame(rows)


def _kill(att, vic, att_side, vic_side, headshot=False, assister=None, assister_side=None):
    return dict(
        attacker_name=att[1] if att else None, attacker_steamid=att[0] if att else None, attacker_side=att_side,
        victim_name=vic[1], victim_steamid=vic[0], victim_side=vic_side,
        assister_name=assister[1] if assister else None, assister_steamid=assister[0] if assister else None,
        assister_side=assister_side, headshot=headshot,
    )


def test_groups_follow_real_teams_across_halftime():
    result = build_result(_ticks(), None, None, None)
    names = [{p.name for p in g.players} for g in result.groups]
    assert {n for _, n in TEAM1} in names
    assert {n for _, n in TEAM2} in names
    assert result.total_rounds == 24
    assert {g.starting_side for g in result.groups} == {"ct", "t"}


def test_clan_names_are_detected_per_group():
    result = build_result(_ticks(), None, None, None)
    group_of = {next(iter(g.players)).name: g for g in result.groups}
    assert group_of["alpha"].clan_name == "Team One"


def test_kills_deaths_assists_headshots_and_teamkills():
    kills = pl.DataFrame([
        _kill(TEAM1[0], TEAM2[0], "ct", "t", headshot=True, assister=TEAM1[1], assister_side="ct"),
        _kill(TEAM1[0], TEAM2[1], "t", "ct", headshot=False),  # segunda mitad, ya cambiaron de lado
        _kill(TEAM1[0], TEAM1[2], "ct", "ct"),                   # teamkill: no suma kill
        _kill(None, TEAM2[3], None, "t"),                         # muerte por caída
    ])
    damages = pl.DataFrame([
        dict(attacker_name="alpha", attacker_steamid=TEAM1[0][0], attacker_side="ct", victim_side="t", dmg_health_real=100),
        dict(attacker_name="alpha", attacker_steamid=TEAM1[0][0], attacker_side="ct", victim_side="ct", dmg_health_real=50),
    ])
    result = build_result(_ticks(), kills, damages, None)
    players = {p.name: p for g in result.groups for p in g.players}

    assert players["alpha"].kills == 2
    assert players["alpha"].headshot_kills == 1
    assert players["alpha"].hs_pct == 50.0
    assert players["alpha"].damage == 100           # el daño a compañeros no cuenta
    assert players["alpha"].adr == round(100 / 24, 1)
    assert players["bravo"].assists == 1
    assert players["charlie"].deaths == 1
    assert players["india"].deaths == 1
    assert players["foxtrot"].deaths == 1


def test_rounds_won_are_attributed_to_the_real_team():
    # El equipo 1 gana todas las rondas: como CT en la primera mitad y como T en la segunda
    rounds = pl.DataFrame([dict(round_num=r, winner="ct" if r <= 12 else "t") for r in range(1, 25)])
    result = build_result(_ticks(), None, None, rounds)
    team1_group = next(g for g in result.groups if any(p.name == "alpha" for p in g.players))
    team2_group = next(g for g in result.groups if g is not team1_group)
    assert team1_group.rounds_won == 24
    assert team2_group.rounds_won == 0


def test_name_change_is_merged_by_internal_id():
    result = build_result(_ticks(rename=(TEAM1[0][0], 20, "alpha_renamed")), None, None, None)
    names = [p.name for g in result.groups for p in g.players]
    assert len(names) == 10
    assert "alpha" in names and "alpha_renamed" not in names  # se usa el nombre más frecuente


def test_result_never_exposes_steamids():
    kills = pl.DataFrame([_kill(TEAM1[0], TEAM2[0], "ct", "t")])
    result = build_result(_ticks(), kills, None, None)
    dumped = str(dataclasses.asdict(result))
    for sid, _ in TEAM1 + TEAM2:
        assert sid not in dumped
    fields = {f.name for f in dataclasses.fields(result.groups[0].players[0])}
    assert not any("steam" in f for f in fields)


def test_empty_ticks_raise_controlled_error():
    with pytest.raises(DemoParseError):
        build_result(pl.DataFrame(), None, None, None)


def test_weapon_kills_only_count_enemy_kills_and_merge_knives():
    def k(att, vic, att_side, vic_side, weapon):
        return {**_kill(att, vic, att_side, vic_side), "weapon": weapon}
    kills = pl.DataFrame([
        k(TEAM1[0], TEAM2[0], "ct", "t", "ak47"),
        k(TEAM1[0], TEAM2[1], "ct", "t", "weapon_ak47"),
        k(TEAM1[0], TEAM2[2], "ct", "t", "awp"),
        k(TEAM1[0], TEAM2[3], "ct", "t", "knife_karambit"),
        k(TEAM1[0], TEAM2[4], "ct", "t", "bayonet"),
        k(TEAM1[0], TEAM1[1], "ct", "ct", "m4a1"),  # teamkill: no cuenta
    ])
    result = build_result(_ticks(), kills, None, None)
    alpha = next(p for g in result.groups for p in g.players if p.name == "alpha")
    assert alpha.weapon_kills == {"ak47": 2, "awp": 1, "knife": 2}
    assert sum(alpha.weapon_kills.values()) == alpha.kills
