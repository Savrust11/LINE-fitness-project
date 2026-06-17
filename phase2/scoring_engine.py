"""
scoring_engine.py - Deterministic scoring for the 15-question aptitude test.

Pass criteria:
  1. No hard-gate failure (Q9 != B AND Q15 != A), AND
  2. Total correct >= 11 / 15
"""

from typing import TypedDict
from phase2.questions import ANSWER_KEY, HARD_GATE_QUESTIONS, QUESTION_IDS


class ScoreResult(TypedDict):
    correct: int
    total: int
    passed: bool
    fail_reason: str | None
    failed_hard_gates: list[str]


def score(answers: dict[str, str]) -> ScoreResult:
    """
    Calculate score and pass/fail outcome.

    Args:
        answers: {"q1": "A", "q2": "B", ..., "q15": "B"}

    Returns:
        ScoreResult dict.

    Raises:
        ValueError: if answers are missing or malformed.
    """
    _validate(answers)

    correct_count = sum(
        1 for qid in QUESTION_IDS if answers[qid] == ANSWER_KEY[qid]
    )

    failed_hard_gates = [
        qid for qid in HARD_GATE_QUESTIONS if answers[qid] != ANSWER_KEY[qid]
    ]

    if failed_hard_gates:
        return ScoreResult(
            correct=correct_count,
            total=len(QUESTION_IDS),
            passed=False,
            fail_reason="hard_gate",
            failed_hard_gates=failed_hard_gates,
        )

    if correct_count >= 11:
        return ScoreResult(
            correct=correct_count,
            total=len(QUESTION_IDS),
            passed=True,
            fail_reason=None,
            failed_hard_gates=[],
        )

    return ScoreResult(
        correct=correct_count,
        total=len(QUESTION_IDS),
        passed=False,
        fail_reason="below_threshold",
        failed_hard_gates=[],
    )


def _validate(answers: dict[str, str]) -> None:
    missing = [qid for qid in QUESTION_IDS if qid not in answers]
    if missing:
        raise ValueError(f"Missing answers: {missing}")

    bad = [(qid, v) for qid, v in answers.items() if v not in ("A", "B")]
    if bad:
        raise ValueError(f"Invalid answer values (must be 'A' or 'B'): {bad}")
