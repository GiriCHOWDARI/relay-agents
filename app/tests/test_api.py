import os
import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Force a fresh, isolated SQLite file per test run and reload the app
    # module so get_default_store() picks up the new path.
    db_path = tmp_path / "test_relay.db"
    monkeypatch.setenv("RELAY_DB_PATH", str(db_path))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    import app.main as main_module
    importlib.reload(main_module)
    return TestClient(main_module.app)


def test_healthz(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_index_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Relay" in res.text


def test_run_bug_ticket(client):
    res = client.post("/api/run", json={"ticket_text": "It crashes with a traceback on empty input."})
    assert res.status_code == 200
    data = res.json()
    assert data["ticket_type"] == "bug"
    assert data["patch"]
    assert data["review_passed"] is True
    assert len(data["trace"]) == 7


def test_run_question_ticket(client):
    res = client.post("/api/run", json={"ticket_text": "What file formats can I upload?"})
    assert res.status_code == 200
    data = res.json()
    assert data["ticket_type"] == "question"
    assert data["patch"] is None
    assert data["review_passed"] is None


def test_run_rejects_empty_ticket(client):
    res = client.post("/api/run", json={"ticket_text": "   "})
    assert res.status_code == 400


def test_run_rejects_overlong_ticket(client):
    res = client.post("/api/run", json={"ticket_text": "x" * 4001})
    assert res.status_code == 400


def test_runs_are_persisted_and_listable(client):
    res = client.post("/api/run", json={"ticket_text": "Please add CSV export support."})
    run_id = res.json()["id"]

    listed = client.get("/api/runs").json()
    assert any(r["id"] == run_id for r in listed)

    fetched = client.get(f"/api/runs/{run_id}")
    assert fetched.status_code == 200
    assert fetched.json()["ticket_type"] == "feature"


def test_get_unknown_run_returns_404(client):
    res = client.get("/api/runs/does-not-exist")
    assert res.status_code == 404
