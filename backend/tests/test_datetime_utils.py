from datetime import date, datetime, timezone
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.config import Settings
from app.database import create_database_engine, initialize_database
from app.datetime_utils import normalize_calendar_date, normalize_datetime_utc
from app.main import create_app
from app.models import RFxConversation, RFxVersion, SourcingEvent
from app.rfx_copilot import _commit_or_raise


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-10", "2026-12-10T11:30:00+00:00"),
        ("2026-12-10T12:00:00", "2026-12-10T06:30:00+00:00"),
        ("2026-12-10T12:00:00Z", "2026-12-10T12:00:00+00:00"),
        ("2026-12-10T17:30:00+05:30", "2026-12-10T12:00:00+00:00"),
    ],
)
def test_normalizes_procurement_datetimes_to_utc(value, expected):
    normalized = normalize_datetime_utc(value)

    assert normalized is not None
    assert normalized.isoformat() == expected
    assert normalized.utcoffset().total_seconds() == 0


def test_normalizes_null_and_calendar_date():
    assert normalize_datetime_utc(None) is None
    assert normalize_calendar_date(None) is None
    assert normalize_calendar_date("2026-12-10") == date(2026, 12, 10)
    assert normalize_calendar_date("2026-12-10T20:00:00Z") == date(2026, 12, 11)


@pytest.mark.parametrize("value", ["not-a-date", "2026/12/10", "2026-02-30"])
def test_rejects_invalid_date_formats(value):
    with pytest.raises(ValueError):
        normalize_datetime_utc(value)


def test_date_only_deadline_is_assumed_in_ist_and_persisted_after_engine_restart(
    tmp_path,
):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'datetime.db'}",
        cors_origins=["http://localhost:5173"],
    )
    app = create_app(settings)

    with TestClient(app) as client:
        draft = client.post("/api/rfx/conversations").json()
        response = client.patch(
            f"/api/rfx/conversations/{draft['conversation_id']}/draft",
            json={
                "delivery_date": "2026-12-10",
                "response_deadline": "2026-12-10",
            },
        )

        assert response.status_code == 200
        result = response.json()
        assert result["version"]["delivery_date"] == "2026-12-10"
        assert result["version"]["response_deadline"] == "2026-12-10T11:30:00+00:00"
        assumption = result["field_provenance"]["response_deadline_time"]
        assert assumption["source"] == "proposed_assumption"
        assert assumption["confirmed"] is False
        assert assumption["value"] == "17:00 Asia/Kolkata"
        conversation_id = draft["conversation_id"]

    restarted_engine = create_database_engine(settings.database_url)
    initialize_database(restarted_engine)
    with Session(restarted_engine) as session:
        conversation = session.exec(
            select(RFxConversation).where(RFxConversation.id == UUID(conversation_id))
        ).one()
        version = session.get(RFxVersion, conversation.version_id)
        event = session.get(SourcingEvent, conversation.event_id)
        assert version is not None
        assert event is not None
        assert version.delivery_date == date(2026, 12, 10)
        assert version.response_deadline == datetime(
            2026, 12, 10, 11, 30, tzinfo=timezone.utc
        )
        assert version.response_deadline.tzinfo is not None
        assert event.delivery_date == version.delivery_date
        assert event.response_deadline == version.response_deadline
    restarted_engine.dispose()


def test_invalid_deadline_returns_validation_error_without_saving(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'invalid-datetime.db'}",
        cors_origins=["http://localhost:5173"],
    )
    app = create_app(settings)

    with TestClient(app) as client:
        draft = client.post("/api/rfx/conversations").json()
        response = client.patch(
            f"/api/rfx/conversations/{draft['conversation_id']}/draft",
            json={"response_deadline": "2026/12/10"},
        )

        assert response.status_code == 422
        unchanged = client.get(
            f"/api/rfx/conversations/{draft['conversation_id']}"
        ).json()
        assert unchanged["version"]["response_deadline"] is None


def test_failed_commit_rolls_back_database_transaction(tmp_path):
    engine = create_database_engine(f"sqlite:///{tmp_path / 'rollback.db'}")
    initialize_database(engine)

    with Session(engine) as session:
        session.add(SourcingEvent(seed_key="duplicate-key", title="Original"))
        _commit_or_raise(session, "test_original_record")
        session.add(SourcingEvent(seed_key="duplicate-key", title="Must roll back"))

        with pytest.raises(HTTPException) as raised:
            _commit_or_raise(session, "test_duplicate_record")

        assert raised.value.status_code == 500
        events = session.exec(
            select(SourcingEvent).where(SourcingEvent.seed_key == "duplicate-key")
        ).all()
        assert len(events) == 1
        assert events[0].title == "Original"
    engine.dispose()
