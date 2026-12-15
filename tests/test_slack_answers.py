"""Steer mode: several messages can end on one run; it is answered once."""

from mimir_agent.slack_bot import _first_answer


def test_a_run_is_answered_once():
    assert _first_answer(9001)
    assert not _first_answer(9001)
    assert _first_answer(9002)
