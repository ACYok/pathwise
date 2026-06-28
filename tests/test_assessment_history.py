import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.assessment import CourseLearningAssessment, FeedbackEvent
from app.models.student_profile import Course
from app.services.assessment import get_assessment_history


def test_assessment_history_merges_course_and_node_events_with_summary():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    base_time = datetime(2026, 6, 26, 9, 0, 0)

    with Session(engine) as db:
        db.add(Course(id=7, name="Operating Systems", status="active"))
        db.add(Course(id=8, name="Other Course", status="active"))
        db.add_all([
            FeedbackEvent(
                user_id=3,
                course_id=7,
                event_type="node_passed",
                node_id=11,
                source_data_json=json.dumps({
                    "score": 88,
                    "node_name": "Process Scheduling",
                    "dimension_scores": {"concept": 90},
                    "weak_points": ["CPU timer"],
                    "recommendation": "Keep going",
                }),
                created_at=base_time - timedelta(hours=3),
            ),
            FeedbackEvent(
                user_id=3,
                course_id=7,
                event_type="branch_reinforced",
                node_id=12,
                source_data_json=json.dumps({
                    "score": 61,
                    "node_name": "Deadlock",
                    "dimension_scores": {"application": 58},
                    "weak_points": ["Resource wait", "CPU timer"],
                    "recommendation": "Practice again",
                    "round": 2,
                }),
                created_at=base_time - timedelta(hours=2),
            ),
            FeedbackEvent(
                user_id=4,
                course_id=7,
                event_type="node_passed",
                node_id=13,
                source_data_json=json.dumps({"score": 100, "node_name": "Other User"}),
                created_at=base_time - timedelta(hours=1),
            ),
        ])
        db.add_all([
            CourseLearningAssessment(
                user_id=3,
                course_id=7,
                overall_score=82,
                dimension_scores_json=json.dumps({"concept": 84}),
                strength_areas_text=json.dumps(["Process Scheduling"]),
                weakness_areas_text=json.dumps(["Deadlock"]),
                recommendation_text="Continue learning",
                assessed_at=base_time,
            ),
            CourseLearningAssessment(
                user_id=3,
                course_id=8,
                overall_score=99,
                assessed_at=base_time,
            ),
        ])
        db.commit()

        history = get_assessment_history(db, user_id=3, course_id=7)

    assert history["summary"] == {
        "total_count": 3,
        "average_score": 77,
        "passed_count": 2,
        "reinforcement_count": 1,
        "latest_score": 82,
        "latest_assessed_at": base_time.isoformat(),
        "weakest_points": ["CPU timer", "Deadlock", "Resource wait"],
    }
    assert [item["id"] for item in history["items"]] == ["course-1", "event-2", "event-1"]
    assert history["items"][0]["kind"] == "course"
    assert history["items"][0]["title"] == "Operating Systems\u7efc\u5408\u8bc4\u4f30"
    assert history["items"][1]["kind"] == "branch"
    assert history["items"][1]["passed"] is False
    assert history["items"][1]["attempt_label"] == "\u7b2c 2 \u8f6e\u8865\u5f3a"
