from datetime import date, datetime

from app.schemas.players import PlayerListItem, PlayerMatch, PlayerProfile, PlayerTotals, PublicTeam, TeamPeriod
from app.services.player_stats import (
    Period, StatRow, age_from_birth_date, build_team_periods, compute_totals, match_result, period_days,
)

NOW = datetime(2026, 12, 10)


def test_renegotiation_with_same_team_is_one_period():
    periods = build_team_periods([
        Period(team_id=1, start=datetime(2026, 1, 1), end=datetime(2026, 6, 1)),
        Period(team_id=1, start=datetime(2026, 6, 1), end=None),  # renegociación
    ], NOW)
    assert len(periods) == 1
    assert periods[0].start == datetime(2026, 1, 1) and periods[0].end is None


def test_different_teams_are_ordered_newest_first():
    periods = build_team_periods([
        Period(team_id=1, start=datetime(2025, 1, 1), end=datetime(2025, 12, 31)),
        Period(team_id=2, start=datetime(2026, 1, 1), end=None),
    ], NOW)
    assert [p.team_id for p in periods] == [2, 1]


def test_returning_to_a_team_later_is_a_new_period():
    periods = build_team_periods([
        Period(team_id=1, start=datetime(2024, 1, 1), end=datetime(2024, 6, 1)),
        Period(team_id=2, start=datetime(2024, 6, 1), end=datetime(2025, 1, 1)),
        Period(team_id=1, start=datetime(2025, 1, 1), end=None),
    ], NOW)
    assert [p.team_id for p in periods] == [1, 2, 1]


def test_period_days_uses_now_for_current_team():
    assert period_days(Period(team_id=1, start=datetime(2026, 12, 1), end=None), NOW) == 9
    assert period_days(Period(team_id=1, start=datetime(2026, 1, 1), end=datetime(2026, 1, 31)), NOW) == 30
    assert period_days(Period(team_id=1, start=datetime(2027, 1, 1), end=None), NOW) == 0  # empieza en el futuro


def test_age():
    assert age_from_birth_date(date(2000, 12, 11), date(2026, 12, 10)) == 25
    assert age_from_birth_date(date(2000, 12, 10), date(2026, 12, 10)) == 26
    assert age_from_birth_date(None, date(2026, 12, 10)) is None


def _row(kills, deaths, damage=None, rounds=None, hs=None, adr=None, rating=None, kast=None):
    return StatRow(kills=kills, deaths=deaths, assists=1, damage=damage, headshot_kills=hs,
                   adr=adr, kast=kast, rating=rating, rounds=rounds)


def test_totals_weight_adr_and_hs_by_rounds_and_kills():
    totals = compute_totals([
        _row(20, 10, damage=2000, rounds=20, hs=10, rating=1.2, kast=70),
        _row(10, 20, damage=1000, rounds=30, hs=0, rating=0.8, kast=60),
    ])
    assert totals["kills"] == 30 and totals["deaths"] == 30 and totals["assists"] == 2
    assert totals["kd"] == 1.0
    assert totals["adr"] == 60.0             # 3000 / 50, no el promedio simple (75)
    assert totals["hs_pct"] == round(100 * 10 / 30, 1)
    assert totals["rating"] == 1.0
    assert totals["kast"] == 65.0


def test_rating_zero_means_unknown_and_is_ignored():
    totals = compute_totals([_row(10, 10, rating=0.0), _row(10, 10, rating=1.1)])
    assert totals["rating"] == 1.1


def test_totals_without_rows():
    totals = compute_totals([])
    assert totals["matches_with_stats"] == 0 and totals["kd"] is None and totals["adr"] is None


def test_match_result():
    assert match_result(16, 10) == "W"
    assert match_result(5, 13) == "L"
    assert match_result(15, 15) == "D"
    assert match_result(None, 13) is None


def test_public_schemas_have_no_contract_fields():
    forbidden = {"salary", "buyout_clause", "duration_months", "proposed_salary", "amount", "transfer_offer_id"}
    for schema in (PlayerListItem, PlayerProfile, TeamPeriod, PlayerMatch, PlayerTotals, PublicTeam):
        assert not forbidden & set(schema.model_fields), schema.__name__


def test_aggregate_weapon_kills_sums_and_sorts_ignoring_missing():
    from app.services.player_stats import aggregate_weapon_kills
    assert aggregate_weapon_kills([{"ak47": 3, "awp": 1}, None, {"awp": 4, "deagle": 0}, {}]) == [
        {"weapon": "awp", "kills": 5}, {"weapon": "ak47", "kills": 3},
    ]
    assert aggregate_weapon_kills([]) == []
