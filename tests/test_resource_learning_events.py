import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.assessment import FeedbackEvent, ResourceLearningEvent
from app.models.resource import ResourceItem
from app.services.assessment import get_assessment_history
from app.services.resource import record_resource_learning_event


def test_record_resource_completion_creates_learning_event_and_feedback_timeline():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    event_time = datetime(2026, 6, 28, 10, 30, 0)

    with Session(engine) as db:
        resource = ResourceItem(
            id=11,
            user_id=7,
            knowledge_node_id="linear-regression",
            course_id=2,
            resource_type="video",
            title="Linear Regression Video",
            content="/media/videos/linear.mp4",
            status="published",
        )
        db.add(resource)
        db.commit()

        result = record_resource_learning_event(
            db,
            user_id=7,
            resource_id=11,
            event_type="completed",
            progress_percent=100,
            duration_seconds=320,
            rating=5,
            note="讲解清楚",
            occurred_at=event_time,
        )

        learning_event = db.query(ResourceLearningEvent).one()
        feedback_event = db.query(FeedbackEvent).one()
        history = get_assessment_history(db, user_id=7, course_id=2)

    assert result["event_type"] == "completed"
    assert result["resource_id"] == 11
    assert learning_event.progress_percent == 100
    assert learning_event.duration_seconds == 320
    assert learning_event.rating == 5
    assert learning_event.note == "讲解清楚"
    assert feedback_event.event_type == "resource_completed"
    source_data = json.loads(feedback_event.source_data_json)
    assert source_data["resource_id"] == 11
    assert source_data["resource_type"] == "video"
    assert source_data["progress_percent"] == 100
    assert history["summary"]["total_count"] == 1
    assert history["items"][0]["kind"] == "resource"
    assert history["items"][0]["title"] == "Linear Regression Video"
    assert history["items"][0]["status_label"] == "资源已完成"


def test_learning_event_rejects_resource_owned_by_another_user():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        resource = ResourceItem(
            user_id=10,
            knowledge_node_id="linear-regression",
            course_id=2,
            resource_type="doc",
            title="Other user's doc",
            content="content",
            status="published",
        )
        db.add(resource)
        db.commit()

        result = record_resource_learning_event(
            db,
            user_id=7,
            resource_id=resource.id,
            event_type="viewed",
        )

        event_count = db.query(ResourceLearningEvent).count()

    assert result["status"] == "not_found"
    assert event_count == 0
