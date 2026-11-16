"""画像版本变化后，节点资源应按需懒加载重生成。"""

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.base import AgentOutput
from app.agents.messages import AgentStatus
from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem, ResourceTask
from app.models.student_profile import StudentProfile, StudentProfileVersion
from app.services.resource import generate_resources_background, get_generation_status, trigger_resource_generation


def _seed_profile(db: Session, version: int = 2) -> StudentProfile:
    profile = StudentProfile(user_id=9, knowledge_base="Python", status="completed")
    db.add(profile)
    db.flush()
    for number in range(1, version + 1):
        db.add(StudentProfileVersion(profile_id=profile.id, version=number, source="test"))
    db.commit()
    return profile


def _seed_path(db: Session, resource_plan: list[str]):
    path = LearningPath(user_id=9, course_id=2, status="active")
    db.add(path)
    db.flush()
    db.add(LearningPathNode(
        path_id=path.id,
        knowledge_node_id="gradient-descent",
        order_index=0,
        status="active",
        resource_plan_json=json.dumps(resource_plan),
    ))
    db.commit()


def _add_published(db: Session, resource_type: str, profile_version: int | None):
    metadata = {"profile_version": profile_version} if profile_version is not None else {}
    db.add(ResourceItem(
        user_id=9,
        knowledge_node_id="gradient-descent",
        course_id=2,
        resource_type=resource_type,
        title=f"{resource_type} resource",
        content="content",
        metadata_json=metadata,
        status="published",
    ))
    db.add(ResourceTask(
        user_id=9,
        knowledge_node_id="gradient-descent",
        course_id=2,
        resource_type=resource_type,
        status="completed",
    ))
    db.commit()


def test_generation_status_reports_resources_built_from_older_profile_as_stale():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _seed_profile(db, version=2)
        _seed_path(db, ["doc", "quiz"])
        _add_published(db, "doc", profile_version=1)
        _add_published(db, "quiz", profile_version=2)

        status = get_generation_status(db, "gradient-descent", 2, user_id=9)

    assert status["status"] == "stale"
    assert status["stale_resource_types"] == ["doc"]


def test_trigger_regenerates_only_resources_from_older_profile_versions():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _seed_profile(db, version=2)
        _seed_path(db, ["doc", "quiz"])
        _add_published(db, "doc", profile_version=1)
        _add_published(db, "quiz", profile_version=2)

        with patch("app.services.resource.threading.Thread") as thread_cls:
            result = trigger_resource_generation(
                db,
                knowledge_node_id="gradient-descent",
                course_id=2,
                user_id=9,
                node_name="Gradient Descent",
            )

        pending_types = [
            task.resource_type
            for task in db.query(ResourceTask).filter_by(
                user_id=9,
                knowledge_node_id="gradient-descent",
                course_id=2,
                status="pending",
            ).all()
        ]

    assert result["status"] == "started"
    assert pending_types == ["doc"]
    assert thread_cls.call_args.kwargs["args"][-1] == ["doc"]


def test_legacy_resources_without_profile_version_are_not_regenerated():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _seed_profile(db, version=2)
        _seed_path(db, ["doc"])
        _add_published(db, "doc", profile_version=None)

        with patch("app.services.resource.threading.Thread") as thread_cls:
            result = trigger_resource_generation(
                db,
                knowledge_node_id="gradient-descent",
                course_id=2,
                user_id=9,
                node_name="Gradient Descent",
            )

    assert result["status"] == "already_generated"
    thread_cls.assert_not_called()


def test_generated_resource_records_current_profile_version():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    class DummyDocAgent:
        async def run(self, _input):
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "title": "梯度下降讲解",
                    "content": "# 梯度下降\n\n按负梯度方向更新参数。",
                    "resource_type": "doc",
                    "metadata": {},
                    "source_model": "deepseek-chat",
                },
            )

    quality_report = {
        "quality_score": 86,
        "quality_level": "good",
        "quality_evaluation": {"overall_score": 86, "verdict": "pass", "dimensions": {}, "case_ready": True},
    }

    with Session(engine) as db:
        _seed_profile(db, version=3)
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()

        with patch("app.services.resource.SessionLocal", return_value=db), patch(
            "app.services.resource.search_knowledge",
            return_value=[{"content": "梯度下降是一种迭代优化算法。"}],
        ), patch("app.services.resource.AGENT_CLASSES", {"doc": DummyDocAgent}), patch(
            "app.services.resource.evaluate_resource_quality",
            new=AsyncMock(return_value=quality_report),
            create=True,
        ):
            generate_resources_background(
                knowledge_node_id="gradient-descent",
                course_id=2,
                node_name="梯度下降",
                category="algorithm",
                description="",
                resource_types=["doc"],
                user_id=9,
            )

        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).one()

    assert item.metadata_json["profile_version"] == 3
