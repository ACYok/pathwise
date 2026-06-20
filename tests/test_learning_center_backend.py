import sys
from pathlib import Path
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.assessment import CourseLearningAssessment, FeedbackEvent
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem, ResourceTask
from app.models.student_profile import Course, StudentProfile
from app.services.assessment import assess_course
from app.services.resource import get_generation_status, get_node_resources


def test_node_resources_are_scoped_by_course():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            ResourceItem(
                knowledge_node_id="shared-node",
                course_id=1,
                resource_type="doc",
                title="Course A doc",
                content="wrong course",
                status="published",
            ),
            ResourceItem(
                knowledge_node_id="shared-node",
                course_id=2,
                resource_type="doc",
                title="Course B doc",
                content="right course",
                status="published",
            ),
        ])
        db.commit()

        resources = get_node_resources(db, "shared-node", course_id=2)

    assert [item["title"] for item in resources] == ["Course B doc"]


def test_generation_status_is_scoped_by_course():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            ResourceTask(
                knowledge_node_id="shared-node",
                course_id=1,
                resource_type="doc",
                status="running",
            ),
            ResourceTask(
                knowledge_node_id="shared-node",
                course_id=2,
                resource_type="doc",
                status="completed",
            ),
        ])
        db.commit()

        status = get_generation_status(db, "shared-node", course_id=2)

    assert status["status"] == "completed"
    assert status["tasks"] == {"doc": "completed"}


def test_course_assessment_uses_real_course_name():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(Course(id=7, name="操作系统", status="active"))
        db.add(StudentProfile(user_id=3, status="completed", learning_goal="掌握进程调度"))
        path = LearningPath(user_id=3, course_id=7, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="process-scheduling",
            order_index=0,
            status="passed",
        ))
        db.add(FeedbackEvent(
            user_id=3,
            course_id=7,
            event_type="node_passed",
            node_id=1,
            source_data_json='{"score": 88, "node_name": "进程调度", "weak_points": []}',
        ))
        db.commit()

        captured = {}

        async def fake_run(self, agent_input):
            captured["course_name"] = agent_input.task_data["course_name"]

            class Result:
                class Status:
                    value = "done"

                status = Status()
                data = {
                    "overall_score": 90,
                    "dimension_scores": {"concept_understanding": 90},
                    "strength_areas": ["进程调度"],
                    "weakness_areas": [],
                    "recommendation": "继续学习",
                }

            return Result()

        with (
            patch("app.services.assessment.CourseAssessmentAgent.run", new=fake_run),
            patch("app.services.feedback.apply_feedback_to_profile", new=Mock(return_value={})),
        ):
            result = assess_course(db, user_id=3, course_id=7)

    assert result["overall_score"] == 90
    assert captured["course_name"] == "操作系统"
