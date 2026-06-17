"""Unit tests for phase2/scoring_engine.py"""

import pytest

from phase2 import scoring_engine
from phase2.questions import ANSWER_KEY, QUESTION_IDS


def _all_correct() -> dict[str, str]:
    return {qid: ANSWER_KEY[qid] for qid in QUESTION_IDS}


def _flip(answers: dict[str, str], qid: str) -> dict[str, str]:
    out = dict(answers)
    out[qid] = "B" if out[qid] == "A" else "A"
    return out


def test_all_correct_passes():
    r = scoring_engine.score(_all_correct())
    assert r["passed"] is True
    assert r["correct"] == 15
    assert r["fail_reason"] is None


def test_eleven_correct_no_hard_gate_passes():
    a = _all_correct()
    # Flip 4 non-hard-gate questions (q1, q2, q3, q4)
    for q in ("q1", "q2", "q3", "q4"):
        a = _flip(a, q)
    r = scoring_engine.score(a)
    assert r["correct"] == 11
    assert r["passed"] is True


def test_ten_correct_fails_below_threshold():
    a = _all_correct()
    for q in ("q1", "q2", "q3", "q4", "q5"):
        a = _flip(a, q)
    r = scoring_engine.score(a)
    assert r["correct"] == 10
    assert r["passed"] is False
    assert r["fail_reason"] == "below_threshold"


def test_hard_gate_q9_fails_even_with_high_score():
    a = _all_correct()
    a = _flip(a, "q9")  # Q9 correct is A → flip to B → hard gate triggers
    r = scoring_engine.score(a)
    assert r["correct"] == 14
    assert r["passed"] is False
    assert r["fail_reason"] == "hard_gate"
    assert "q9" in r["failed_hard_gates"]


def test_hard_gate_q15_fails_even_with_high_score():
    a = _all_correct()
    a = _flip(a, "q15")
    r = scoring_engine.score(a)
    assert r["passed"] is False
    assert r["fail_reason"] == "hard_gate"
    assert "q15" in r["failed_hard_gates"]


def test_hard_gate_beats_threshold():
    a = _all_correct()
    a = _flip(a, "q9")
    # flip enough non-hard-gate to drop to exactly 11 correct
    for q in ("q1", "q2", "q3"):
        a = _flip(a, q)
    r = scoring_engine.score(a)
    assert r["passed"] is False
    assert r["fail_reason"] == "hard_gate"


def test_missing_answer_raises():
    a = _all_correct()
    del a["q5"]
    with pytest.raises(ValueError):
        scoring_engine.score(a)


def test_invalid_answer_value_raises():
    a = _all_correct()
    a["q1"] = "C"
    with pytest.raises(ValueError):
        scoring_engine.score(a)
