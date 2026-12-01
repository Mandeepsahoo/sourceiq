from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_client(tmp_path):
    app = create_app(
        Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path / 'test.db'}",
            cors_origins=["http://localhost:5173"],
        )
    )
    return TestClient(app)


def test_health_check_confirms_database_is_ready(tmp_path):
    with make_client(tmp_path) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_events_start_empty_and_created_event_persists(tmp_path):
    with make_client(tmp_path) as client:
        assert client.get("/api/events").json() == []

        created = client.post("/api/events", json={"title": "Packaging RFx"})
        listed = client.get("/api/events")

    assert created.status_code == 201
    assert created.json()["title"] == "Packaging RFx"
    assert created.json()["status"] == "draft"
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == created.json()["id"]


def test_invalid_event_title_uses_standard_error_response(tmp_path):
    with make_client(tmp_path) as client:
        response = client.post("/api/events", json={"title": "   "})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["message"] == "Enter an RFx title."
