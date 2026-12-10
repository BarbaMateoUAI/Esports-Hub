"""Patrón State de partidos: transiciones automáticas (hora, demo) y acciones del admin."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.matches import MatchStatus
from app.services.states.context import MatchContext

NOW = datetime(2026, 12, 10, 18, 0)


def _match(status, minutes_from_now=60):
    return SimpleNamespace(status=status, scheduled_time=NOW + timedelta(minutes=minutes_from_now))


def test_upcoming_stays_upcoming_before_scheduled_time():
    m = _match(MatchStatus.UPCOMING, 30)
    assert MatchContext(m).sync_with_clock(NOW) is False
    assert m.status == MatchStatus.UPCOMING


def test_upcoming_becomes_live_when_time_arrives():
    m = _match(MatchStatus.UPCOMING, 0)
    assert MatchContext(m).sync_with_clock(NOW) is True
    assert m.status == MatchStatus.LIVE


def test_live_goes_back_to_upcoming_if_rescheduled_to_future():
    m = _match(MatchStatus.LIVE, -30)
    ctx = MatchContext(m)
    ctx.reschedule(NOW + timedelta(days=1), NOW)
    assert m.status == MatchStatus.UPCOMING
    assert isinstance(ctx.state, type(MatchContext(_match(MatchStatus.UPCOMING)).state))


def test_awaiting_demo_and_finished_ignore_the_clock():
    for status in (MatchStatus.AWAITING_DEMO, MatchStatus.FINISHED):
        m = _match(status, 600)  # aunque la hora sea futura, no vuelve a "próximo"
        assert MatchContext(m).sync_with_clock(NOW) is False
        assert m.status == status


def test_admin_marks_awaiting_demo_only_from_live():
    m = _match(MatchStatus.LIVE, -90)
    MatchContext(m).mark_awaiting_demo()
    assert m.status == MatchStatus.AWAITING_DEMO

    for status in (MatchStatus.UPCOMING, MatchStatus.AWAITING_DEMO, MatchStatus.FINISHED):
        with pytest.raises(HTTPException) as exc:
            MatchContext(_match(status)).mark_awaiting_demo()
        assert exc.value.status_code == 400


def test_resume_live_from_awaiting_demo_respects_the_clock():
    past = _match(MatchStatus.AWAITING_DEMO, -90)
    MatchContext(past).resume_live(NOW)
    assert past.status == MatchStatus.LIVE

    future = _match(MatchStatus.AWAITING_DEMO, 90)
    MatchContext(future).resume_live(NOW)
    assert future.status == MatchStatus.UPCOMING


@pytest.mark.parametrize("status", [MatchStatus.LIVE, MatchStatus.AWAITING_DEMO])
def test_confirming_demo_finishes_the_match(status):
    m = _match(status, -90)
    MatchContext(m).check_can_upload_demo()  # no lanza
    assert MatchContext(m).on_demo_confirmed() is True
    assert m.status == MatchStatus.FINISHED


def test_cannot_upload_or_confirm_demo_before_the_match_starts():
    m = _match(MatchStatus.UPCOMING, 60)
    with pytest.raises(HTTPException):
        MatchContext(m).check_can_upload_demo()
    with pytest.raises(HTTPException):
        MatchContext(m).on_demo_confirmed()
    assert m.status == MatchStatus.UPCOMING


def test_finished_match_rejects_new_upload_and_goes_back_when_demo_is_reverted():
    m = _match(MatchStatus.FINISHED, -90)
    with pytest.raises(HTTPException):
        MatchContext(m).check_can_upload_demo()
    MatchContext(m).on_demo_reverted()
    assert m.status == MatchStatus.AWAITING_DEMO


def test_reverting_a_demo_does_not_change_live_matches():
    m = _match(MatchStatus.LIVE, -90)
    assert MatchContext(m).on_demo_reverted() is False
    assert m.status == MatchStatus.LIVE


@pytest.mark.parametrize("status", [MatchStatus.AWAITING_DEMO, MatchStatus.FINISHED])
def test_ended_matches_cannot_be_rescheduled(status):
    m = _match(status, -90)
    original = m.scheduled_time
    with pytest.raises(HTTPException):
        MatchContext(m).reschedule(NOW + timedelta(days=2), NOW)
    assert m.scheduled_time == original and m.status == status
