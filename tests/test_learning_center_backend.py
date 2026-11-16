import json
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.assessment import CourseLearningAssessment, FeedbackEvent
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.models.knowledge_point import CourseKnowledgePoint  # noqa: F401
from app.models.resource import ResourceItem, ResourceTask
from app.models.student_profile import Course, StudentProfile
from app.agents.base import AgentOutput
from app.agents.messages import AgentStatus
from app.services.assessment import assess_course, evaluate_branch_with_llm
from app.services import resource as resource_service
from app.services.resource import (
    build_resource_profile_context,
    generate_resources_background,
    get_generation_status,
    get_node_resources,
    list_user_path_resources,
    save_openmaic_classroom_resource,
    trigger_resource_generation,
)
from app.services.remotion_video import (
    build_video_spec,
    render_video_resource,
)
from app.services.path_planner import _build_path_response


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


def test_node_resources_include_saved_openmaic_classroom_outside_resource_plan():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="classroom-node",
            order_index=0,
            status="completed",
            resource_plan_json='["video"]',
        ))
        db.add_all([
            ResourceItem(
                user_id=9,
                knowledge_node_id="classroom-node",
                course_id=2,
                resource_type="doc",
                title="Filtered doc",
                content="not planned",
                status="published",
            ),
            ResourceItem(
                user_id=9,
                knowledge_node_id="classroom-node",
                course_id=2,
                resource_type="video",
                title="Planned video",
                content="/media/videos/planned.mp4",
                status="published",
            ),
            ResourceItem(
                user_id=9,
                knowledge_node_id="classroom-node",
                course_id=2,
                resource_type="openmaic_classroom",
                title="AI classroom",
                content="http://localhost:3000/classroom/class-1",
                metadata_json={"classroom_id": "class-1"},
                status="published",
            ),
        ])
        db.commit()

        resources = get_node_resources(db, "classroom-node", course_id=2, user_id=9)

    assert [item["resource_type"] for item in resources] == ["video", "openmaic_classroom"]
    assert resources[1]["metadata_json"]["classroom_id"] == "class-1"


def test_node_resources_backfill_openmaic_classroom_from_storage(tmp_path, monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    classroom_dir = tmp_path / "classrooms"
    classroom_dir.mkdir()
    (classroom_dir / "J7h-iwOiFX.json").write_text(json.dumps({
        "id": "J7h-iwOiFX",
        "createdAt": "2026-07-11T09:17:23.611Z",
        "stage": {"name": "课程引入：如何度量函数族的复杂度？"},
        "scenes": [
            {"title": "覆盖数的定义与公式"},
            {"title": "覆盖数的核心关联：VC维"},
        ],
    }), encoding="utf-8")
    (classroom_dir / "VIuJkSM0De.json").write_text(json.dumps({
        "id": "VIuJkSM0De",
        "createdAt": "2026-07-03T11:39:46.510Z",
        "stage": {"name": "历史课堂：覆盖数"},
        "scenes": [{"title": "覆盖数历史讲解"}],
    }), encoding="utf-8")
    (classroom_dir / "other.json").write_text(json.dumps({
        "id": "other",
        "createdAt": "2026-07-11T09:10:00.000Z",
        "stage": {"name": "不相关课堂"},
        "scenes": [{"title": "支持向量机"}],
    }), encoding="utf-8")
    monkeypatch.setattr(resource_service, "OPENMAIC_CLASSROOM_DATA_DIR", classroom_dir)

    with Session(engine) as db:
        resources = get_node_resources(
            db,
            "covering-number",
            course_id=4,
            node_name="覆盖数",
        )
        row = db.query(ResourceItem).filter_by(
            knowledge_node_id="covering-number",
            course_id=4,
            resource_type="openmaic_classroom",
            status="published",
        ).one()

    assert len(resources) == 1
    assert resources[0]["content"] == "http://localhost:3000/classroom/J7h-iwOiFX"
    assert resources[0]["metadata_json"]["classroom_id"] == "J7h-iwOiFX"
    assert resources[0]["metadata_json"]["scenes_count"] == 2
    assert resources[0]["metadata_json"]["recovered_from_storage"] is True
    assert row.content == "http://localhost:3000/classroom/J7h-iwOiFX"


def test_openmaic_backfill_prefers_exact_node_title_over_recent_related_description(tmp_path, monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    classroom_dir = tmp_path / "classrooms"
    classroom_dir.mkdir()
    (classroom_dir / "covering-recent.json").write_text(json.dumps({
        "id": "covering-recent",
        "createdAt": "2026-07-11T09:17:23.611Z",
        "stage": {
            "name": "\u8986\u76d6\u6570\u7684\u5b9a\u4e49\u4e0e\u516c\u5f0f",
            "description": "\u673a\u5668\u5b66\u4e60\u7edf\u8ba1\u7406\u8bba\u4e2d\u7684\u590d\u6742\u5ea6\u5de5\u5177",
        },
        "scenes": [
            {"title": "\u8986\u76d6\u6570\u7684\u5b9a\u4e49\u4e0e\u516c\u5f0f"},
            {"title": "VC \u7ef4"},
        ],
    }), encoding="utf-8")
    (classroom_dir / "machine-learning-older.json").write_text(json.dumps({
        "id": "machine-learning-older",
        "createdAt": "2026-06-01T09:17:23.611Z",
        "stage": {"name": "\u4ec0\u4e48\u662f\u673a\u5668\u5b66\u4e60\uff1f"},
        "scenes": [
            {"title": "\u4ec0\u4e48\u662f\u673a\u5668\u5b66\u4e60\uff1f"},
            {"title": "\u673a\u5668\u5b66\u4e60\u7684\u4e3b\u8981\u7c7b\u578b"},
        ],
    }), encoding="utf-8")
    monkeypatch.setattr(resource_service, "OPENMAIC_CLASSROOM_DATA_DIR", classroom_dir)

    with Session(engine) as db:
        resources = get_node_resources(
            db,
            "machine-learning",
            course_id=4,
            node_name="\u673a\u5668\u5b66\u4e60",
        )

    assert len(resources) == 1
    assert resources[0]["content"] == "http://localhost:3000/classroom/machine-learning-older"
    assert resources[0]["metadata_json"]["classroom_id"] == "machine-learning-older"


def test_openmaic_backfill_prefers_stage_title_over_scene_title_match(tmp_path, monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    classroom_dir = tmp_path / "classrooms"
    classroom_dir.mkdir()
    (classroom_dir / "advanced-recent.json").write_text(json.dumps({
        "id": "advanced-recent",
        "createdAt": "2026-07-01T09:17:23.611Z",
        "stage": {"name": "McDiarmid \u4e0d\u7b49\u5f0f"},
        "scenes": [
            {"title": "\u673a\u5668\u5b66\u4e60\u4e2d\u7684 McDiarmid \u4e0d\u7b49\u5f0f"}
        ],
    }), encoding="utf-8")
    (classroom_dir / "machine-learning-older.json").write_text(json.dumps({
        "id": "machine-learning-older",
        "createdAt": "2026-06-01T09:17:23.611Z",
        "stage": {"name": "\u4ec0\u4e48\u662f\u673a\u5668\u5b66\u4e60\uff1f"},
        "scenes": [{"title": "\u673a\u5668\u5b66\u4e60\u7684\u4e3b\u8981\u7c7b\u578b"}],
    }), encoding="utf-8")
    monkeypatch.setattr(resource_service, "OPENMAIC_CLASSROOM_DATA_DIR", classroom_dir)

    with Session(engine) as db:
        resources = get_node_resources(
            db,
            "machine-learning",
            course_id=4,
            node_name="\u673a\u5668\u5b66\u4e60",
        )

    assert resources[0]["content"] == "http://localhost:3000/classroom/machine-learning-older"


def test_openmaic_backfill_replaces_stale_recovered_classroom_when_better_match_exists(tmp_path, monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    classroom_dir = tmp_path / "classrooms"
    classroom_dir.mkdir()
    (classroom_dir / "covering-recent.json").write_text(json.dumps({
        "id": "covering-recent",
        "createdAt": "2026-07-11T09:17:23.611Z",
        "stage": {
            "name": "\u8986\u76d6\u6570\u7684\u5b9a\u4e49\u4e0e\u516c\u5f0f",
            "description": "\u673a\u5668\u5b66\u4e60\u7edf\u8ba1\u7406\u8bba\u4e2d\u7684\u590d\u6742\u5ea6\u5de5\u5177",
        },
        "scenes": [{"title": "\u8986\u76d6\u6570\u7684\u5b9a\u4e49\u4e0e\u516c\u5f0f"}],
    }), encoding="utf-8")
    (classroom_dir / "machine-learning-older.json").write_text(json.dumps({
        "id": "machine-learning-older",
        "createdAt": "2026-06-01T09:17:23.611Z",
        "stage": {"name": "\u4ec0\u4e48\u662f\u673a\u5668\u5b66\u4e60\uff1f"},
        "scenes": [{"title": "\u673a\u5668\u5b66\u4e60\u7684\u4e3b\u8981\u7c7b\u578b"}],
    }), encoding="utf-8")
    monkeypatch.setattr(resource_service, "OPENMAIC_CLASSROOM_DATA_DIR", classroom_dir)

    with Session(engine) as db:
        db.add(ResourceItem(
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="openmaic_classroom",
            title="\u673a\u5668\u5b66\u4e60 AI \u4e92\u52a8\u8bfe\u5802",
            content="http://localhost:3000/classroom/covering-recent",
            metadata_json={
                "classroom_id": "covering-recent",
                "classroom_url": "http://localhost:3000/classroom/covering-recent",
                "recovered_from_storage": True,
            },
            status="published",
        ))
        db.commit()

        resources = get_node_resources(
            db,
            "machine-learning",
            course_id=4,
            node_name="\u673a\u5668\u5b66\u4e60",
        )
        rows = db.query(ResourceItem).filter_by(
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="openmaic_classroom",
        ).order_by(ResourceItem.id.asc()).all()

    assert resources[0]["content"] == "http://localhost:3000/classroom/machine-learning-older"
    assert [row.status for row in rows] == ["archived", "published"]
    assert rows[1].metadata_json["classroom_id"] == "machine-learning-older"


def test_openmaic_classroom_resources_are_scoped_to_current_user():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="openmaic_classroom",
            title="\u673a\u5668\u5b66\u4e60 \u667a\u5f84\u4e92\u52a8\u8bfe\u5802",
            content="http://localhost:3000/classroom/user-9-ml",
            metadata_json={
                "classroom_id": "user-9-ml",
                "classroom_url": "http://localhost:3000/classroom/user-9-ml",
                "user_id": 9,
                "node_name": "\u673a\u5668\u5b66\u4e60",
            },
            status="published",
        ))
        db.commit()

        own_resources = get_node_resources(
            db,
            "machine-learning",
            course_id=4,
            user_id=9,
            node_name="\u673a\u5668\u5b66\u4e60",
        )
        other_resources = get_node_resources(
            db,
            "machine-learning",
            course_id=4,
            user_id=10,
            node_name="\u673a\u5668\u5b66\u4e60",
        )

    assert [item["content"] for item in own_resources] == ["http://localhost:3000/classroom/user-9-ml"]
    assert not any(item["resource_type"] == "openmaic_classroom" for item in other_resources)


def test_openmaic_classroom_reuses_same_user_matching_topic_without_cross_user_leakage():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            ResourceItem(
                user_id=9,
                knowledge_node_id="ml-intro",
                course_id=4,
                resource_type="openmaic_classroom",
                title="\u4ec0\u4e48\u662f\u673a\u5668\u5b66\u4e60\uff1f \u667a\u5f84\u4e92\u52a8\u8bfe\u5802",
                content="http://localhost:3000/classroom/user-9-ml",
                metadata_json={
                    "classroom_id": "user-9-ml",
                    "classroom_url": "http://localhost:3000/classroom/user-9-ml",
                    "user_id": 9,
                    "node_name": "\u673a\u5668\u5b66\u4e60",
                },
                status="published",
            ),
            ResourceItem(
                user_id=10,
                knowledge_node_id="machine-learning",
                course_id=4,
                resource_type="openmaic_classroom",
                title="\u673a\u5668\u5b66\u4e60 \u667a\u5f84\u4e92\u52a8\u8bfe\u5802",
                content="http://localhost:3000/classroom/user-10-ml",
                metadata_json={
                    "classroom_id": "user-10-ml",
                    "classroom_url": "http://localhost:3000/classroom/user-10-ml",
                    "user_id": 10,
                    "node_name": "\u673a\u5668\u5b66\u4e60",
                },
                status="published",
            ),
        ])
        db.commit()

        resources = get_node_resources(
            db,
            "machine-learning",
            course_id=4,
            user_id=9,
            node_name="\u673a\u5668\u5b66\u4e60",
        )
        rows = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="openmaic_classroom",
            status="published",
        ).all()

    assert [item["content"] for item in resources] == ["http://localhost:3000/classroom/user-9-ml"]
    assert len(rows) == 1
    assert rows[0].metadata_json["reused_from_resource_id"] is not None


def test_resource_generation_tasks_are_scoped_by_user():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="video",
            status="completed",
        ))
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="video",
            title="\u7528\u6237 9 \u89c6\u9891",
            content="/media/videos/user-9.mp4",
            status="published",
        ))
        db.commit()

        with patch("app.services.resource.threading.Thread") as thread_cls:
            result = trigger_resource_generation(
                db,
                knowledge_node_id="machine-learning",
                course_id=4,
                user_id=10,
                node_name="\u673a\u5668\u5b66\u4e60",
            )

        tasks = db.query(ResourceTask).filter_by(
            knowledge_node_id="machine-learning",
            course_id=4,
            resource_type="video",
        ).order_by(ResourceTask.user_id.asc()).all()

    assert result["status"] == "started"
    assert [task.user_id for task in tasks] == [9, 10]
    thread_cls.assert_called_once()


def test_save_openmaic_classroom_resource_updates_existing_node_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        first = save_openmaic_classroom_resource(
            db,
            knowledge_node_id="classroom-node",
            course_id=2,
            user_id=9,
            node_name="Classroom Node",
            classroom_id="class-1",
            classroom_url="http://localhost:3000/classroom/class-1",
            job_id="job-1",
            scenes_count=5,
            source_resource_ids=[11, 12],
        )
        second = save_openmaic_classroom_resource(
            db,
            knowledge_node_id="classroom-node",
            course_id=2,
            user_id=9,
            node_name="Classroom Node",
            classroom_id="class-2",
            classroom_url="http://localhost:3000/classroom/class-2",
            job_id="job-2",
            scenes_count=6,
            source_resource_ids=[11, 12, 13],
        )
        rows = db.query(ResourceItem).filter_by(
            knowledge_node_id="classroom-node",
            course_id=2,
            resource_type="openmaic_classroom",
            status="published",
        ).all()

    assert first["id"] == second["id"]
    assert len(rows) == 1
    assert second["content"] == "http://localhost:3000/classroom/class-2"
    assert second["metadata_json"]["classroom_id"] == "class-2"
    assert second["metadata_json"]["job_id"] == "job-2"
    assert second["metadata_json"]["scenes_count"] == 6
    assert second["metadata_json"]["source_resource_ids"] == [11, 12, 13]
    assert rows[0].content == "http://localhost:3000/classroom/class-2"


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


def test_user_path_resource_list_is_scoped_by_course():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="shared-node",
            order_index=0,
            status="active",
        ))
        db.add_all([
            ResourceItem(
                user_id=9,
                knowledge_node_id="shared-node",
                course_id=1,
                resource_type="doc",
                title="Course A doc",
                content="wrong course",
                status="published",
            ),
            ResourceItem(
                user_id=9,
                knowledge_node_id="shared-node",
                course_id=2,
                resource_type="doc",
                title="Course B doc",
                content="right course",
                status="published",
            ),
        ])
        db.commit()

        result = list_user_path_resources(db, user_id=9, course_id=2, page=1, page_size=20)

    assert result["total"] == 1
    assert [item["title"] for item in result["items"]] == ["Course B doc"]


def test_resource_profile_context_includes_student_and_path_strategy():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(StudentProfile(
            user_id=9,
            status="completed",
            major="Software Engineering",
            learning_goal="Complete engineering projects",
            weak_points="Theory derivation",
            resource_preference="code practice and hands-on cases",
        ))
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="project",
            order_index=0,
            status="active",
            personalization_strategy="practice_heavy",
            resource_plan_json='["doc", "code", "quiz"]',
            personalization_reason="Goal favors engineering practice and code cases",
            success_criteria="Code practice passes and quiz reaches 80",
            task_profile_json=(
                '{"task_type":"project_practice","task_title":"Project practice: engineering case",'
                '"required":true,"learning_depth":"deep","resource_plan":["doc","code","quiz"],'
                '"action_steps":["Read case","Complete coding practice","Pass check"],'
                '"completion_gate":{"type":"practice_and_quiz","min_score":80},'
                '"failure_policy":{"creates_branch":true,"next_action":"Return to prerequisite theory"}}'
            ),
        ))
        db.commit()

        context = build_resource_profile_context(db, user_id=9, course_id=2, knowledge_node_id="project")

    assert "Software Engineering" in context
    assert "code practice" in context
    assert "practice_heavy" in context
    assert "Code practice passes" in context
    assert "project_practice" in context
    assert "Complete coding practice" in context

def test_course_assessment_uses_real_course_name():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(Course(id=7, name="鎿嶄綔绯荤粺", status="active"))
        db.add(StudentProfile(user_id=3, status="completed", learning_goal="鎺屾彙杩涚▼璋冨害"))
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
            source_data_json='{"score": 88, "node_name": "杩涚▼璋冨害", "weak_points": []}',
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
                    "strength_areas": ["杩涚▼璋冨害"],
                    "weakness_areas": [],
                    "recommendation": "缁х画瀛︿範",
                }

            return Result()

        with (
            patch("app.services.assessment.CourseAssessmentAgent.run", new=fake_run),
            patch("app.services.feedback.apply_feedback_to_profile", new=Mock(return_value={})),
        ):
            result = assess_course(db, user_id=3, course_id=7)

    assert result["overall_score"] == 90
    assert captured["course_name"] == "鎿嶄綔绯荤粺"


def test_remotion_video_resource_renders_to_playable_media(tmp_path):
    llm_text = """
    ```json
    {
      "title": "Linear Regression Video",
      "subtitle": "Understand prediction with a line",
      "scenes": [
        {
          "heading": "Problem hook",
          "narration": "We use housing price prediction to understand linear regression.",
          "visual": "scatter plot and fitted line",
          "bullets": ["input feature", "prediction target"],
          "duration_seconds": 6
        }
      ]
    }
    ```
    """
    spec = build_video_spec(llm_text, node_name="Linear Regression", description="Basic machine learning model")

    calls = []

    def fake_run(cmd, cwd, timeout, check, capture_output, text):
        calls.append((cmd, cwd, timeout, check, capture_output, text))
        output_path = Path(cmd[-1])
        output_path.write_bytes(b"fake mp4")

    result = render_video_resource(
        spec,
        knowledge_node_id="linear-regression",
        course_id=2,
        storage_root=tmp_path / "storage",
        frontend_dir=tmp_path / "frontend",
        run_command=fake_run,
        npm_command="npm",
    )

    assert result["video_url"].startswith("/media/videos/")
    assert result["video_url"].endswith(".mp4")
    assert Path(result["file_path"]).read_bytes() == b"fake mp4"
    assert Path(result["spec_path"]).exists()
    assert calls
    assert calls[0][0][:3] == ["npm", "run", "render:resource-video"]


def test_video_generator_prompt_requires_teacher_led_storyboard_fields():
    from app.prompts.resource_generator import VIDEO_GENERATOR_SYSTEM_PROMPT

    assert "老师讲解型" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "shots" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "board_steps" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "teacher_cue" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "checkpoint_question" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "不要返回 Markdown" in VIDEO_GENERATOR_SYSTEM_PROMPT


def test_build_video_spec_normalizes_teacher_led_shots():
    llm_text = json.dumps({
        "title": "梯度下降老师讲解",
        "subtitle": "用一次参数更新理解梯度下降",
        "teaching_goal": "理解梯度下降如何沿着损失下降方向更新参数",
        "hook": "为什么模型会自己变得更准？",
        "shots": [
            {
                "type": "concept",
                "heading": "先写出核心想法",
                "narration": "我们先把梯度下降看成沿着坡度往低处走。",
                "teacher_cue": "在白板左侧写下目标函数，在右侧标出下降方向。",
                "board_steps": [
                    {
                        "label": "目标",
                        "content": "让损失函数 J(theta) 变小",
                        "note": "每次只走一小步",
                        "kind": "definition",
                    },
                    {
                        "label": "方向",
                        "content": "沿负梯度方向更新参数",
                        "kind": "formula",
                    },
                ],
                "emphasis": ["损失函数", "负梯度"],
                "duration_seconds": 14,
            }
        ],
        "summary": "梯度下降就是按坡度信息逐步降低损失。",
        "checkpoint_question": "如果学习率太大，参数更新会发生什么？",
    }, ensure_ascii=False)

    spec = build_video_spec(llm_text, node_name="梯度下降", description="机器学习中的参数优化方法")

    assert spec["teaching_goal"] == "理解梯度下降如何沿着损失下降方向更新参数"
    assert spec["hook"] == "为什么模型会自己变得更准？"
    assert spec["summary"] == "梯度下降就是按坡度信息逐步降低损失。"
    assert spec["checkpoint_question"] == "如果学习率太大，参数更新会发生什么？"
    assert len(spec["shots"]) == 1
    shot = spec["shots"][0]
    assert shot["type"] == "concept"
    assert shot["teacher_cue"].startswith("在白板左侧")
    assert shot["emphasis"] == ["损失函数", "负梯度"]
    assert shot["board_steps"][0]["label"] == "目标"
    assert shot["board_steps"][1]["kind"] == "formula"
    assert spec["duration_seconds"] == 14


def test_build_video_spec_converts_legacy_scenes_to_teacher_led_shots():
    llm_text = json.dumps({
        "title": "旧格式视频",
        "subtitle": "旧格式也要能播放",
        "scenes": [
            {
                "heading": "拆开核心概念",
                "narration": "先看定义，再看使用条件。",
                "visual": "三栏结构图",
                "bullets": ["定义", "条件", "误区"],
                "duration_seconds": 10,
            }
        ],
    }, ensure_ascii=False)

    spec = build_video_spec(llm_text, node_name="进程调度", description="操作系统调度策略")

    assert "shots" in spec
    assert spec["shots"][0]["heading"] == "拆开核心概念"
    assert spec["shots"][0]["type"] == "concept"
    assert spec["shots"][0]["teacher_cue"] == "围绕三栏结构图逐步讲解。"
    assert [step["content"] for step in spec["shots"][0]["board_steps"]] == ["定义", "条件", "误区"]
    assert spec["shots"][0]["board_steps"][0]["kind"] == "definition"


def test_build_video_spec_preserves_prompt_allowed_check_board_step_kind():
    llm_text = json.dumps({
        "shots": [
            {
                "type": "summary",
                "heading": "总结自测",
                "narration": "最后用一个问题检查自己是否理解。",
                "teacher_cue": "在白板右侧写下自测问题。",
                "board_steps": [
                    {
                        "label": "自测",
                        "content": "用自己的话复述关键步骤",
                        "note": "检查是否真正理解",
                        "kind": "check",
                    }
                ],
                "emphasis": ["自测"],
                "duration_seconds": 8,
            }
        ]
    }, ensure_ascii=False)

    spec = build_video_spec(llm_text, node_name="自测", description="检查理解")

    assert spec["shots"][0]["board_steps"][0]["kind"] == "check"


def test_build_video_spec_ignores_non_finite_durations():
    spec = build_video_spec(
        json.dumps({
            "shots": [
                {
                    "type": "concept",
                    "heading": "异常时长",
                    "narration": "时长异常也要生成安全分镜。",
                    "teacher_cue": "写下安全时长。",
                    "board_steps": [{"label": "安全", "content": "使用默认时长", "kind": "check"}],
                    "duration_seconds": "Infinity",
                }
            ]
        }, ensure_ascii=False),
        node_name="安全时长",
        description="避免 LLM 输出异常数字",
    )

    assert spec["shots"][0]["duration_seconds"] == 10
    assert spec["duration_seconds"] == spec["shots"][0]["duration_seconds"]


def test_build_video_spec_uses_defaults_without_placeholders():
    spec = build_video_spec(
        '{"scenes":[{"bullets":["??","  ","observe change"],"duration_seconds":6}]}',
        node_name="Gradient Descent",
        description="Understand parameter updates in machine learning",
    )

    serialized = json.dumps(spec, ensure_ascii=False)
    assert spec["title"]
    assert spec["subtitle"]
    assert "??" not in serialized
    assert "Core concept" not in serialized
    assert "concept visual" not in serialized
    assert "teaching video" not in serialized
    assert spec["scenes"][0]["heading"]
    assert spec["scenes"][0]["visual"]
    assert spec["scenes"][0]["bullets"] == ["observe change"]

def test_branch_evaluation_allows_pending_branch_when_source_node_already_passed():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="linear-regression",
            order_index=0,
            status="passed",
        )
        db.add(node)
        db.flush()
        branch = LearningPathBranch(node_id=node.id, status="pending", reason='{"weak_points":["review"]}')
        db.add(branch)
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id=node.knowledge_node_id,
            course_id=2,
            resource_type="quiz",
            title="节点练习题",
            content=json.dumps({"questions": [{"question": "q", "answer": "a"}]}),
            status="published",
        ))
        db.commit()

        async def fake_run(self, agent_input):
            class Result:
                class Status:
                    value = "done"

                status = Status()
                data = {
                    "passed": True,
                    "score": 86,
                    "dimension_scores": {"overall_mastery": 86},
                    "understanding_summary": "Branch review passed",
                    "weak_points": [],
                    "recommendation": "Continue",
                }

            return Result()

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=fake_run),
            patch("app.services.assessment._get_node_name", return_value="Linear Regression"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
            patch("app.services.path_planner.get_graph_data", return_value={"nodes": [], "edges": []}),
            patch("app.services.path_planner.adjust_path_after_evaluation", return_value=None),
        ):
            result = evaluate_branch_with_llm(
                db,
                user_id=9,
                branch_id=branch.id,
                quiz_results=[{"question": "q", "student_answer": "a", "correct_answer": "a", "is_correct": True}],
            )

        assert "error" not in result
        assert result["passed"] is True
        assert result["branch_id"] == branch.id
        db.refresh(branch)
        db.refresh(node)
        assert branch.status == "completed"
        assert node.status == "passed"

def test_passed_branch_evaluation_survives_noncritical_profile_update_failure():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="kkt-conditions",
            order_index=0,
            status="branching",
        )
        db.add(node)
        db.flush()
        branch = LearningPathBranch(node_id=node.id, status="pending", reason='{"weak_points":["review"]}')
        db.add(branch)
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id=node.knowledge_node_id,
            course_id=2,
            resource_type="quiz",
            title="节点练习题",
            content=json.dumps({"questions": [{"question": "q", "answer": "a"}]}),
            status="published",
        ))
        db.commit()

        async def fake_run(self, agent_input):
            class Result:
                class Status:
                    value = "done"

                status = Status()
                data = {
                    "passed": True,
                    "score": 88,
                    "dimension_scores": {"overall_mastery": 88},
                    "understanding_summary": "Branch review passed",
                    "weak_points": [],
                    "recommendation": "Continue",
                }

            return Result()

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=fake_run),
            patch("app.services.assessment._get_node_name", return_value="KKT Conditions"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
            patch("app.services.path_planner.get_graph_data", return_value={"nodes": [], "edges": []}),
            patch("app.services.path_planner.adjust_path_after_evaluation", return_value=None),
            patch("app.services.assessment._incremental_update_profile", side_effect=RuntimeError("profile write failed")),
        ):
            result = evaluate_branch_with_llm(
                db,
                user_id=9,
                branch_id=branch.id,
                quiz_results=[{"question": "q", "student_answer": "a", "correct_answer": "a", "is_correct": True}],
            )

        assert "error" not in result
        assert result["passed"] is True
        assert result["score"] == 88
        db.refresh(branch)
        db.refresh(node)
        assert branch.status == "completed"
        assert node.status == "passed"
def test_completed_branch_evaluation_is_idempotent_for_repeat_submit():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="kkt-conditions",
            order_index=0,
            status="passed",
        )
        db.add(node)
        db.flush()
        branch = LearningPathBranch(node_id=node.id, status="completed", reason='{"weak_points":["review"]}')
        db.add(branch)
        db.add(FeedbackEvent(
            user_id=9,
            course_id=2,
            event_type="branch_passed",
            node_id=node.id,
            source_data_json=json.dumps({
                "score": 91,
                "node_name": "KKT Conditions",
                "dimension_scores": {"overall_mastery": 91},
                "weak_points": [],
                "recommendation": "Continue",
                "understanding_summary": "Already passed",
            }, ensure_ascii=False),
        ))
        db.commit()

        with patch("app.services.path_planner.get_graph_data", return_value={"nodes": [], "edges": []}):
            result = evaluate_branch_with_llm(
                db,
                user_id=9,
                branch_id=branch.id,
                quiz_results=[{"question": "q", "student_answer": "a", "correct_answer": "a", "is_correct": True}],
            )

        assert "error" not in result
        assert result["passed"] is True
        assert result["score"] == 91
        assert result["branch_id"] == branch.id

def test_failed_branch_evaluation_keeps_pending_branch_node_branching():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="linear-regression",
            order_index=0,
            status="passed",
        )
        db.add(node)
        db.flush()
        branch = LearningPathBranch(node_id=node.id, status="pending", reason='{"weak_points":["review"]}')
        db.add(branch)
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id=node.knowledge_node_id,
            course_id=2,
            resource_type="quiz",
            title="节点练习题",
            content=json.dumps({"questions": [{"question": "q", "answer": "a"}]}),
            status="published",
        ))
        db.commit()

        async def fake_run(self, agent_input):
            class Result:
                class Status:
                    value = "done"

                status = Status()
                data = {
                    "passed": False,
                    "score": 58,
                    "dimension_scores": {"overall_mastery": 58},
                    "understanding_summary": "Needs more reinforcement",
                    "weak_points": ["normal equation"],
                    "recommendation": "Review the derivation",
                }

            return Result()

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=fake_run),
            patch("app.services.assessment._get_node_name", return_value="Linear Regression"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            result = evaluate_branch_with_llm(
                db,
                user_id=9,
                branch_id=branch.id,
                quiz_results=[{"question": "q", "student_answer": "a", "correct_answer": "b", "is_correct": False}],
            )

        assert "error" not in result
        assert result["passed"] is False
        db.refresh(branch)
        db.refresh(node)
        assert branch.status == "pending"
        assert node.status == "branching"

def test_pending_branch_is_exposed_as_branching_without_mutating_path_response():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="linear-regression",
            order_index=0,
            status="passed",
        )
        db.add(node)
        db.flush()
        branch = LearningPathBranch(node_id=node.id, status="pending", reason='{"source":"makeup"}')
        db.add(branch)
        db.commit()

        with patch("app.services.path_planner.get_graph_session", side_effect=RuntimeError("graph unavailable")):
            response = _build_path_response(db, path, [node], "")

        assert response["nodes"][0]["status"] == "branching"
        assert response["nodes"][0]["branch_id"] == branch.id
        db.refresh(node)
        assert node.status == "passed"


def test_trigger_resource_generation_regenerates_legacy_video_script_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="legacy-video-node",
            course_id=2,
            resource_type="video",
            status="completed",
        ))
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id="legacy-video-node",
            course_id=2,
            resource_type="video",
            title="Legacy video script",
            content="# Video Script\nNarration only",
            status="published",
        ))
        db.commit()

        with patch("app.services.resource.threading.Thread") as thread_cls:
            result = trigger_resource_generation(
                db,
                knowledge_node_id="legacy-video-node",
                course_id=2,
                user_id=9,
                node_name="Legacy Video Node",
            )

        assert result["status"] == "started"
        assert "video" in thread_cls.call_args.kwargs["args"][-1]
        task = db.query(ResourceTask).filter_by(
            user_id=9,
            knowledge_node_id="legacy-video-node",
            course_id=2,
            resource_type="video",
        ).one()
        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="legacy-video-node",
            course_id=2,
            resource_type="video",
        ).one()
        assert task.status == "pending"
        assert item.status == "archived"
        thread_cls.assert_called_once()


def test_trigger_resource_generation_uses_path_node_resource_plan():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="visual-node",
            order_index=0,
            status="active",
            resource_plan_json='["video", "mindmap"]',
        ))
        db.commit()

        with patch("app.services.resource.threading.Thread") as thread_cls:
            result = trigger_resource_generation(
                db,
                knowledge_node_id="visual-node",
                course_id=2,
                user_id=9,
                node_name="Visual Node",
            )

        assert result["status"] == "started"
        tasks = db.query(ResourceTask).filter_by(
            knowledge_node_id="visual-node",
            course_id=2,
        ).all()
        assert [task.resource_type for task in tasks] == ["video", "mindmap"]
        assert thread_cls.call_args.kwargs["args"][-1] == ["video", "mindmap"]


def test_node_resource_filter_explains_profile_skipped_and_weakened_types():
    from app.services.resource import get_node_resource_filter

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(StudentProfile(
            user_id=9,
            status="completed",
            resource_preference="prefer visual resources and no documents",
            resource_blueprint_json=json.dumps({
                "preferred_resource_types": ["video", "mindmap"],
                "excluded_resource_types": ["doc"],
                "allowed_resource_types": ["video", "mindmap", "quiz", "code"],
                "rationale": "Profile favors visual learning and avoids documents.",
            }),
        ))
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="visual-node",
            order_index=0,
            status="active",
            personalization_strategy="standard",
            resource_plan_json='["video", "mindmap"]',
        ))
        db.commit()

        result = get_node_resource_filter(db, user_id=9, course_id=2, knowledge_node_id="visual-node")

    assert result["recommended_resource_types"] == ["video", "mindmap"]
    assert result["preferred_resource_types"] == ["video", "mindmap"]
    assert result["skipped_resource_types"] == ["doc"]
    assert result["weakened_resource_types"] == ["quiz", "code"]
    assert result["type_reasons"]["video"].startswith("Ranked #1")
    assert "profile preference" in result["type_reasons"]["doc"]
    assert "not in this node" in result["type_reasons"]["quiz"]


def test_trigger_resource_generation_restarts_stale_missing_video_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    stale_time = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    with Session(engine) as db:
        completed_types = ["doc", "quiz", "mindmap", "code"]
        db.add_all([
            ResourceTask(
                user_id=9,
                knowledge_node_id="stale-video-node",
                course_id=2,
                resource_type=resource_type,
                status="completed",
            )
            for resource_type in completed_types
        ])
        db.add_all([
            ResourceItem(
                user_id=9,
                knowledge_node_id="stale-video-node",
                course_id=2,
                resource_type=resource_type,
                title=f"{resource_type} resource",
                content=f"{resource_type} content",
                status="published",
            )
            for resource_type in completed_types
        ])
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="stale-video-node",
            course_id=2,
            resource_type="video",
            status="pending",
            created_at=stale_time,
        ))
        db.commit()

        with patch("app.services.resource.threading.Thread") as thread_cls:
            result = trigger_resource_generation(
                db,
                knowledge_node_id="stale-video-node",
                course_id=2,
                user_id=9,
                node_name="Stale Video Node",
            )

        assert result["status"] == "started"
        task = db.query(ResourceTask).filter_by(
            user_id=9,
            knowledge_node_id="stale-video-node",
            course_id=2,
            resource_type="video",
        ).one()
        assert task.status == "pending"
        assert task.error_msg is None
        assert task.created_at > stale_time
        thread_cls.assert_called_once()
        assert thread_cls.call_args.kwargs["daemon"] is True
        assert thread_cls.call_args.kwargs["args"][-1] == ["video"]


def test_generation_status_uses_path_node_resource_plan():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="visual-status-node",
            order_index=0,
            status="active",
            resource_plan_json='["video"]',
        ))
        db.add_all([
            ResourceTask(
                user_id=9,
                knowledge_node_id="visual-status-node",
                course_id=2,
                resource_type="doc",
                status="error",
                error_msg="not recommended anymore",
            ),
            ResourceTask(
                user_id=9,
                knowledge_node_id="visual-status-node",
                course_id=2,
                resource_type="video",
                status="completed",
            ),
        ])
        db.commit()

        status = get_generation_status(db, "visual-status-node", 2, user_id=9)

    assert status["status"] == "completed"
    assert status["tasks"] == {"video": "completed"}
    assert status["task_errors"] == {}


def test_generation_status_marks_stale_running_task():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            knowledge_node_id="stale-status-node",
            course_id=2,
            resource_type="video",
            status="running",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=20),
        ))
        db.commit()

        status = get_generation_status(db, "stale-status-node", 2)

    assert status["status"] == "stale"
    assert status["tasks"] == {"video": "running"}


def test_generation_status_includes_failed_task_errors():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            knowledge_node_id="failed-video-node",
            course_id=2,
            resource_type="video",
            status="error",
            error_msg="Remotion render failed",
        ))
        db.commit()

        status = get_generation_status(db, "failed-video-node", 2)

    assert status["status"] == "error"
    assert status["tasks"] == {"video": "error"}
    assert status["task_errors"] == {"video": "Remotion render failed"}


def test_background_generation_marks_pending_task_error_when_knowledge_search_fails():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            knowledge_node_id="search-fails-node",
            course_id=2,
            resource_type="video",
            status="pending",
        ))
        db.commit()

        with patch("app.services.resource.SessionLocal", return_value=db), patch(
            "app.services.resource.search_knowledge",
            side_effect=RuntimeError("knowledge backend unavailable"),
        ):
            generate_resources_background(
                knowledge_node_id="search-fails-node",
                course_id=2,
                node_name="Search Fails Node",
                category="",
                description="",
                resource_types=["video"],
            )

        task = db.query(ResourceTask).filter_by(
            knowledge_node_id="search-fails-node",
            course_id=2,
            resource_type="video",
        ).one()
        assert task.status == "error"
        assert "knowledge backend unavailable" in task.error_msg


def test_background_generation_stores_external_quality_score_in_resource_metadata():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    class DummyDocAgent:
        async def run(self, _input):
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "title": "逻辑回归讲解文档",
                    "content": "# 逻辑回归\n\n逻辑回归用于二分类任务，核心是 sigmoid 函数。",
                    "resource_type": "doc",
                    "metadata": {"generator": "test"},
                    "source_model": "deepseek-chat",
                },
            )

    quality_report = {
        "quality_score": 87,
        "quality_level": "good",
        "quality_evaluation": {
            "overall_score": 87,
            "verdict": "pass",
            "dimensions": {
                "factual_grounding": 90,
                "knowledge_alignment": 88,
                "personalization": 80,
                "format_validity": 92,
                "learning_value": 85,
            },
            "hallucination_risks": [],
            "missing_points": [],
            "revision_suggestions": ["补充一个二分类案例。"],
            "case_ready": True,
            "evaluator_model": "qwen-eval",
        },
    }

    with Session(engine) as db:
        with patch("app.services.resource.SessionLocal", return_value=db), patch(
            "app.services.resource.search_knowledge",
            return_value=[{"content": "教材说明：逻辑回归使用 sigmoid 函数建模二分类概率。"}],
        ), patch("app.services.resource.AGENT_CLASSES", {"doc": DummyDocAgent}), patch(
            "app.services.resource.evaluate_resource_quality",
            new=AsyncMock(return_value=quality_report),
            create=True,
        ):
            generate_resources_background(
                knowledge_node_id="logistic-regression",
                course_id=2,
                node_name="逻辑回归",
                category="algorithm",
                description="二分类模型",
                profile_context="学生偏好案例驱动学习。",
                resource_types=["doc"],
                user_id=9,
            )

        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="logistic-regression",
            course_id=2,
            resource_type="doc",
        ).one()

    assert item.metadata_json["generator"] == "test"
    assert item.metadata_json["quality_score"] == 87
    assert item.metadata_json["quality_level"] == "good"
    assert item.metadata_json["quality_evaluation"]["verdict"] == "pass"
    assert item.metadata_json["quality_evaluation"]["dimensions"]["factual_grounding"] == 90
    assert item.metadata_json["quality_evaluation"]["evaluator_model"] == "qwen-eval"


def test_personalized_resource_plan_excludes_docs_for_text_averse_profile():
    from app.services.path_personalization import build_profile_resource_blueprint, build_personalized_node_plan

    profile = {
        "learning_goal": "prepare for practical ML projects",
        "resource_preference": "I do not like text documents; prefer video and hands-on code practice",
    }
    blueprint = build_profile_resource_blueprint(profile)
    graph_data = {
        "nodes": [
            {
                "id": "project-node",
                "name": "Project practice",
                "category": "tool",
                "description": "hands-on implementation",
            }
        ],
        "edges": [],
    }
    planned = [{"knowledge_node_id": "project-node", "order_index": 0}]

    result = build_personalized_node_plan(planned, graph_data, {**profile, "resource_blueprint": blueprint}, {})

    assert "doc" not in result[0]["resource_plan"]
    assert "video" in result[0]["resource_plan"]
    assert "code" in result[0]["resource_plan"]


def test_user_path_resource_list_filters_unplanned_resource_types():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="video-only-node",
            order_index=0,
            status="active",
            resource_plan_json='["video"]',
        ))
        db.add_all([
            ResourceItem(
                user_id=9,
                knowledge_node_id="video-only-node",
                course_id=2,
                resource_type="doc",
                title="Old doc",
                content="should not be pushed",
                status="published",
            ),
            ResourceItem(
                user_id=9,
                knowledge_node_id="video-only-node",
                course_id=2,
                resource_type="video",
                title="Preferred video",
                content="/media/videos/demo.mp4",
                status="published",
            ),
            ResourceItem(
                user_id=9,
                knowledge_node_id="video-only-node",
                course_id=2,
                resource_type="openmaic_classroom",
                title="Saved classroom",
                content="http://localhost:3000/classroom/class-1",
                status="published",
            ),
        ])
        db.commit()

        result = list_user_path_resources(db, user_id=9, course_id=2, page=1, page_size=20)

    assert result["total"] == 2
    assert {item["resource_type"] for item in result["items"]} == {"video", "openmaic_classroom"}


def test_profile_resource_blueprint_excludes_every_disliked_resource_type():
    from app.services.path_personalization import build_profile_resource_blueprint

    cases = [
        ("do not like documents, prefer video", "doc"),
        ("do not like video, prefer quiz", "video"),
        ("do not like mindmap, prefer documents", "mindmap"),
        ("do not like quiz, prefer video", "quiz"),
        ("do not like code, prefer documents", "code"),
    ]

    for preference, resource_type in cases:
        blueprint = build_profile_resource_blueprint({"resource_preference": preference})
        assert resource_type in blueprint["excluded_resource_types"]
        assert resource_type not in blueprint["allowed_resource_types"]
        assert resource_type not in blueprint["preferred_resource_types"]
