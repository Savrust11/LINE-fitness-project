"""
web_app.py - Flask blueprint for the aptitude test web app.

Routes:
  GET  /test/<session_token>            → render the 15-question form
  POST /test/<session_token>/submit     → score, schedule result, redirect to /done
  GET  /test/<session_token>/done       → completion page
"""

import logging
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, abort

from phase2 import session_store, scoring_engine, result_scheduler
from phase2.questions import QUESTIONS, QUESTION_IDS

logger = logging.getLogger(__name__)

test_app = Blueprint("test_app", __name__, template_folder="templates", static_folder="static")


@test_app.route("/test/<session_token>", methods=["GET"])
def show_form(session_token: str):
    session = session_store.get_session(session_token)
    if session is None:
        return render_template("test_invalid.html"), 404

    status = session.get("status")
    if status in ("submitted", "passed", "failed", "result_delivery_failed", "contract_error"):
        return render_template("test_already_done.html"), 200

    if session_store.is_expired(session):
        return render_template("test_expired.html"), 410

    if status != "registered":
        return render_template("test_invalid.html"), 400

    return render_template(
        "test_form.html",
        session_token=session_token,
        questions=QUESTIONS,
    )


@test_app.route("/test/<session_token>/submit", methods=["POST"])
def submit(session_token: str):
    session = session_store.get_session(session_token)
    if session is None:
        return render_template("test_invalid.html"), 404
    if session.get("status") != "registered":
        return render_template("test_already_done.html"), 200
    if session_store.is_expired(session):
        return render_template("test_expired.html"), 410

    answers: dict[str, str] = {}
    for qid in QUESTION_IDS:
        val = request.form.get(qid, "").strip().upper()
        if val not in ("A", "B"):
            return render_template(
                "test_form.html",
                session_token=session_token,
                questions=QUESTIONS,
                error="すべての設問にご回答ください。",
            ), 400
        answers[qid] = val

    try:
        result = scoring_engine.score(answers)
    except ValueError as exc:
        logger.warning("Scoring error: %s", exc)
        abort(400)

    submitted_at = datetime.now(timezone.utc).astimezone()
    session_store.update_session(
        session_token,
        {
            "status": "submitted",
            "answers": answers,
            "submitted_at": submitted_at.isoformat(),
            "result": dict(result),
        },
    )

    result_scheduler.schedule_result_delivery(session_token, submitted_at)
    return redirect(url_for("test_app.done", session_token=session_token))


@test_app.route("/test/<session_token>/done", methods=["GET"])
def done(session_token: str):
    session = session_store.get_session(session_token)
    if session is None:
        return render_template("test_invalid.html"), 404
    return render_template("test_done.html")
