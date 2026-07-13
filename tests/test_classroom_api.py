import sys
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api import classroom as classroom_api
from app.services import personalized_classroom as classroom_service
from app.services.personalized_classroom import CLASSROOM_RUNS
from app.services.resource import OPENMAIC_CLASSROOM_RESOURCE_TYPE


def _client(monkeypatch, db="db-session"):
    app = FastAPI()
    app.include_router(classroom_api.router)
    app.dependency_overrides[classroom_api.get_db] = lambda: db
    monkeypatch.setattr(
        classroom_api.auth_service,
        "get_current_user",
        lambda token, db: SimpleNamespace(id=42),
    )
    return TestClient(app)


def _resource(**overrides):
    data = {
        "id": 101,
        "user_id": 42,
        "course_id": 2,
        "knowledge_node_id": "linear-regression",
        "resource_type": OPENMAIC_CLASSROOM_RESOURCE_TYPE,
        "status": "published",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_generate_api_returns_run_data_and_passes_user_and_request_fields(monkeypatch):
    calls = []

    def fake_start(db, **kwargs):
        calls.append((db, kwargs))
        return {
            "run_id": "run-1",
            "status": "running",
            "resource_id": None,
            "classroom_url": None,
            "openmaic_job_id": "job-1",
            "poll_interval_ms": 3000,
            "message": "started",
        }

    monkeypatch.setattr(classroom_api, "start_personalized_classroom_generation", fake_start)
    client = _client(monkeypatch)

    response = client.post(
        "/api/classroom/generate",
        headers={"Authorization": "Bearer token"},
        json={
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "node_name": "Linear Regression",
            "branch_id": 5,
            "force_regenerate": True,
        },
    )

    assert response.status_code == 200
    assert response.json()["data"]["run_id"] == "run-1"
    assert calls == [
        (
            "db-session",
            {
                "user_id": 42,
                "course_id": 2,
                "knowledge_node_id": "linear-regression",
                "node_name": "Linear Regression",
                "branch_id": 5,
                "force_regenerate": True,
            },
        )
    ]


def test_status_api_returns_404_for_not_found(monkeypatch):
    monkeypatch.setattr(
        classroom_api,
        "get_personalized_classroom_status",
        lambda db, run_id, user_id: {"run_id": run_id, "status": "not_found", "message": "missing"},
    )
    client = _client(monkeypatch)

    response = client.get("/api/classroom/status/missing-run", headers={"Authorization": "Bearer token"})

    assert response.status_code == 404


def test_status_api_uses_current_user_for_run_authorization(monkeypatch):
    calls = []

    def fake_status(db, run_id, user_id):
        calls.append((db, run_id, user_id))
        return {"run_id": run_id, "status": "not_found", "message": "missing"}

    monkeypatch.setattr(classroom_api, "get_personalized_classroom_status", fake_status)
    client = _client(monkeypatch)

    response = client.get("/api/classroom/status/run-for-other-user", headers={"Authorization": "Bearer token"})

    assert response.status_code == 404
    assert calls == [("db-session", "run-for-other-user", 42)]


def test_status_api_returns_404_for_cached_run_owned_by_another_user(monkeypatch):
    CLASSROOM_RUNS.clear()
    CLASSROOM_RUNS["cached-run"] = {
        "run_id": "cached-run",
        "status": "running",
        "user_id": 7,
        "openmaic_job_id": "job-other-user",
    }
    client = _client(monkeypatch)

    response = client.get("/api/classroom/status/cached-run", headers={"Authorization": "Bearer token"})

    assert response.status_code == 404
    assert CLASSROOM_RUNS == {}


def test_events_api_calls_event_proxy_and_returns_data(monkeypatch):
    calls = []

    def fake_record(db, **kwargs):
        calls.append((db, kwargs))
        return {"id": 9, "resource_id": kwargs["resource_id"], "event_type": kwargs["event_type"]}

    monkeypatch.setattr(classroom_api, "record_personalized_classroom_event", fake_record)
    client = _client(monkeypatch)

    response = client.post(
        "/api/classroom/events",
        headers={"Authorization": "Bearer token"},
        json={
            "resource_id": 101,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "event_type": "completed",
            "progress_percent": 100,
            "duration_seconds": 60,
            "rating": 5,
            "note": "clear",
        },
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"id": 9, "resource_id": 101, "event_type": "completed"}
    assert calls == [
        (
            "db-session",
            {
                "user_id": 42,
                "resource_id": 101,
                "course_id": 2,
                "knowledge_node_id": "linear-regression",
                "event_type": "completed",
                "progress_percent": 100,
                "duration_seconds": 60,
                "rating": 5,
                "note": "clear",
            },
        )
    ]


def test_events_api_returns_404_for_not_found(monkeypatch):
    monkeypatch.setattr(
        classroom_api,
        "record_personalized_classroom_event",
        lambda db, **kwargs: {"status": "not_found", "error": "missing resource"},
    )
    client = _client(monkeypatch)

    response = client.post(
        "/api/classroom/events",
        headers={"Authorization": "Bearer token"},
        json={
            "resource_id": 999,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "event_type": "viewed",
        },
    )

    assert response.status_code == 404


def test_events_api_wrong_owner_returns_404_and_does_not_record(monkeypatch):
    calls = []
    monkeypatch.setattr(
        classroom_service,
        "record_resource_learning_event",
        lambda *args, **kwargs: calls.append((args, kwargs)) or {"id": 1},
    )
    db = SimpleNamespace(get=lambda model, resource_id: _resource(user_id=7))
    client = _client(monkeypatch, db=db)

    response = client.post(
        "/api/classroom/events",
        headers={"Authorization": "Bearer token"},
        json={
            "resource_id": 101,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "event_type": "viewed",
        },
    )

    assert response.status_code == 404
    assert calls == []


def test_events_api_unowned_classroom_resource_returns_404_and_does_not_record(monkeypatch):
    calls = []
    monkeypatch.setattr(
        classroom_service,
        "record_resource_learning_event",
        lambda *args, **kwargs: calls.append((args, kwargs)) or {"id": 1},
    )
    db = SimpleNamespace(get=lambda model, resource_id: _resource(user_id=None))
    client = _client(monkeypatch, db=db)

    response = client.post(
        "/api/classroom/events",
        headers={"Authorization": "Bearer token"},
        json={
            "resource_id": 101,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "event_type": "viewed",
        },
    )

    assert response.status_code == 404
    assert calls == []


def test_events_api_wrong_course_or_node_returns_error_and_does_not_record(monkeypatch):
    calls = []
    monkeypatch.setattr(
        classroom_service,
        "record_resource_learning_event",
        lambda *args, **kwargs: calls.append((args, kwargs)) or {"id": 1},
    )
    db = SimpleNamespace(get=lambda model, resource_id: _resource(course_id=99))
    client = _client(monkeypatch, db=db)

    response = client.post(
        "/api/classroom/events",
        headers={"Authorization": "Bearer token"},
        json={
            "resource_id": 101,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "event_type": "completed",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == -1
    assert body["data"]["status"] == "context_mismatch"
    assert calls == []


def test_events_api_non_classroom_resource_returns_error_and_does_not_record(monkeypatch):
    calls = []
    monkeypatch.setattr(
        classroom_service,
        "record_resource_learning_event",
        lambda *args, **kwargs: calls.append((args, kwargs)) or {"id": 1},
    )
    db = SimpleNamespace(get=lambda model, resource_id: _resource(resource_type="doc"))
    client = _client(monkeypatch, db=db)

    response = client.post(
        "/api/classroom/events",
        headers={"Authorization": "Bearer token"},
        json={
            "resource_id": 101,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "event_type": "feedback",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == -1
    assert body["data"]["status"] == "invalid_resource_type"
    assert calls == []


def test_main_registers_classroom_generate_route(monkeypatch):
    from app.main import app as main_app

    try:
        main_app.dependency_overrides[classroom_api.get_db] = lambda: "db-session"
        monkeypatch.setattr(
            classroom_api.auth_service,
            "get_current_user",
            lambda token, db: SimpleNamespace(id=42),
        )
        monkeypatch.setattr(
            classroom_api,
            "start_personalized_classroom_generation",
            lambda db, **kwargs: {
                "run_id": "main-run",
                "status": "running",
                "resource_id": None,
                "classroom_url": None,
                "openmaic_job_id": "job-main",
                "poll_interval_ms": 3000,
                "message": "started",
            },
        )

        response = TestClient(main_app).post(
            "/api/classroom/generate",
            headers={"Authorization": "Bearer token"},
            json={"course_id": 2, "knowledge_node_id": "linear-regression"},
        )
    finally:
        main_app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["data"]["run_id"] == "main-run"
