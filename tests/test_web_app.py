"""Integration tests for phase2 web app (form rendering + submission)."""

import os
import shutil
import tempfile

import pytest


@pytest.fixture
def app(monkeypatch):
    tmp = tempfile.mkdtemp()
    monkeypatch.setenv("STORAGE_DIR", tmp)
    monkeypatch.setenv("MOCK_PHASE2", "true")
    monkeypatch.setenv("RESULT_DELAY_MINUTES", "1")
    monkeypatch.setenv("PUBLIC_HOST", "http://localhost:8000")

    # Reimport config + dependents to pick up patched env
    import importlib
    from phase2 import config_phase2, session_store, web_app, result_scheduler
    importlib.reload(config_phase2)
    importlib.reload(session_store)
    importlib.reload(result_scheduler)
    importlib.reload(web_app)
    from phase2 import webhook_server
    importlib.reload(webhook_server)

    yield webhook_server.app

    shutil.rmtree(tmp, ignore_errors=True)


def test_health(app):
    client = app.test_client()
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json["phase"] == 2


def test_invalid_token_returns_404(app):
    client = app.test_client()
    r = client.get("/test/not-a-real-token")
    assert r.status_code == 404


def test_form_renders_for_valid_session(app):
    from phase2 import session_store
    s = session_store.create_session("Utest1", "テストユーザー")
    client = app.test_client()
    r = client.get(f"/test/{s['session_token']}")
    assert r.status_code == 200
    body = r.data.decode("utf-8")
    assert "適性審査" in body
    assert "Q1." in body
    assert "Q15." in body


def test_submit_records_answers_and_redirects(app):
    from phase2 import session_store
    from phase2.questions import ANSWER_KEY, QUESTION_IDS
    s = session_store.create_session("Utest2", "テスト2")
    client = app.test_client()
    form = {qid: ANSWER_KEY[qid] for qid in QUESTION_IDS}
    r = client.post(f"/test/{s['session_token']}/submit", data=form, follow_redirects=False)
    assert r.status_code in (302, 303)
    updated = session_store.get_session(s["session_token"])
    assert updated["status"] == "submitted"
    assert updated["result"]["passed"] is True
    assert updated["result"]["correct"] == 15


def test_double_submit_blocked(app):
    from phase2 import session_store
    from phase2.questions import ANSWER_KEY, QUESTION_IDS
    s = session_store.create_session("Utest3", "テスト3")
    client = app.test_client()
    form = {qid: ANSWER_KEY[qid] for qid in QUESTION_IDS}
    client.post(f"/test/{s['session_token']}/submit", data=form)
    # Second attempt: form should not be re-rendered, "already done" page shown
    r = client.get(f"/test/{s['session_token']}")
    assert "回答済み" in r.data.decode("utf-8")
