from app.services.demo_assignment import (
    GroupInput, PlayerInput, name_similarity, suggest_matches, validate_assignment,
)

TEAM_A, TEAM_B = 10, 20
LINEUPS = {TEAM_A: {1, 2, 3, 4, 5}, TEAM_B: {6, 7, 8, 9, 11}}


def _groups(team_a=TEAM_A, team_b=TEAM_B, count_a=5, count_b=5):
    return [
        GroupInput(group_id=100, group_key="A", team_id=team_a, player_count=count_a),
        GroupInput(group_id=200, group_key="B", team_id=team_b, player_count=count_b),
    ]


def _players(assign_a=(1, 2, 3, 4, 5), assign_b=(6, 7, 8, 9, 11)):
    players = []
    for i, pro in enumerate(assign_a):
        players.append(PlayerInput(parsed_player_id=i, group_id=100, parsed_name=f"a{i}", pro_id=pro))
    for i, pro in enumerate(assign_b):
        players.append(PlayerInput(parsed_player_id=10 + i, group_id=200, parsed_name=f"b{i}", pro_id=pro))
    return players


def _validate(groups, players):
    return validate_assignment(groups, players, (TEAM_A, TEAM_B), LINEUPS)


def test_valid_assignment_passes():
    res = _validate(_groups(), _players())
    assert res.ok and res.errors == [] and res.warnings == []


def test_same_team_for_both_groups_is_rejected():
    res = _validate(_groups(team_b=TEAM_A), _players())
    assert any("mismo equipo" in e for e in res.errors)


def test_group_without_team_is_rejected():
    res = _validate(_groups(team_a=None), _players())
    assert any("no tiene un equipo" in e for e in res.errors)


def test_team_outside_match_is_rejected():
    res = _validate(_groups(team_a=999), _players())
    assert any("no juega este partido" in e for e in res.errors)


def test_web_player_assigned_twice_is_rejected():
    res = _validate(_groups(), _players(assign_a=(1, 1, 3, 4, 5)))
    assert any("asignado a 'a0' y a 'a1'" in e for e in res.errors)


def test_unassigned_player_is_rejected():
    players = _players()
    players[0].pro_id = None
    res = _validate(_groups(), players)
    assert any("debe asignarse" in e for e in res.errors)


def test_ignored_player_is_allowed():
    players = _players()
    players[0].pro_id = None
    players[0].ignored = True
    assert _validate(_groups(), players).ok


def test_assigned_and_ignored_at_once_is_rejected():
    players = _players()
    players[0].ignored = True
    assert not _validate(_groups(), players).ok


def test_player_from_other_lineup_is_rejected():
    res = _validate(_groups(), _players(assign_a=(1, 2, 3, 4, 6), assign_b=(7, 8, 9, 11)))
    assert any("alineación" in e for e in res.errors)


def test_group_size_other_than_five_only_warns():
    groups = _groups(count_a=6)
    players = _players()
    players.append(PlayerInput(parsed_player_id=99, group_id=100, parsed_name="sub", ignored=True))
    res = _validate(groups, players)
    assert res.ok
    assert any("6 jugadores" in w for w in res.warnings)


def test_name_similarity_is_case_insensitive():
    assert name_similarity("ZywOo", "zywoo") == 1.0
    assert name_similarity("s1mple ", "S1MPLE") == 1.0
    assert name_similarity("apEX", "Magisk") < 0.5


def test_suggestions_exact_and_near_matches():
    parsed = {1: "ZYWOO", 2: "apEX-", 3: "unknown_guy", 4: "Spinx"}
    candidates = {10: "ZywOo", 11: "apEX", 12: "Spinx", 13: "flameZ"}
    assert suggest_matches(parsed, candidates) == {1: 10, 2: 11, 4: 12}


def test_suggestions_never_reuse_a_web_player():
    parsed = {1: "flameZ", 2: "flamez"}
    result = suggest_matches(parsed, {13: "flameZ"})
    assert list(result.values()) == [13]
