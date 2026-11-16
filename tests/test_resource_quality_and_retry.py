"""资源生成的质量门槛、重试与版本归档。"""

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
from app.models.resource import ResourceItem, ResourceTask
from app.services.resource import generate_resources_background


def _quality(verdict: str = "pass", score: int = 86) -> dict:
    return {
        "quality_score": score,
        "quality_level": "good" if verdict == "pass" else "poor",
        "quality_evaluation": {
            "overall_score": score,
            "verdict": verdict,
            "dimensions": {},
            "case_ready": verdict == "pass",
        },
    }


def _agent_output(content: str = "生成内容") -> AgentOutput:
    return AgentOutput(
        status=AgentStatus.DONE,
        data={
            "title": "梯度下降讲解",
            "content": content,
            "resource_type": "doc",
            "metadata": {},
            "source_model": "deepseek-chat",
        },
    )


class DummyDocAgent:
    async def run(self, _input):
        return _agent_output()


class FailingQualityDocAgent:
    async def run(self, _input):
        return _agent_output()


class FlakyDocAgent:
    attempts = 0

    async def run(self, _input):
        FlakyDocAgent.attempts += 1
        if FlakyDocAgent.attempts < 3:
            raise RuntimeError("temporary model error")
        return _agent_output()


def _run_generation(db: Session, agent_cls, quality: dict | AsyncMock | None = None, chunks: list[dict] | None = None):
    quality_mock = quality if isinstance(quality, AsyncMock) else AsyncMock(return_value=quality or _quality())
    with patch("app.services.resource.SessionLocal", return_value=db), patch(
        "app.services.resource.search_knowledge",
        return_value=chunks if chunks is not None else [{"content": "梯度下降是一种迭代优化算法。"}],
    ), patch("app.services.resource.AGENT_CLASSES", {"doc": agent_cls}), patch(
        "app.services.resource.evaluate_resource_quality",
        new=quality_mock,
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
    return quality_mock


def test_failed_quality_evaluation_does_not_publish_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()

        _run_generation(db, FailingQualityDocAgent, quality=_quality("fail", 40))

        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).first()
        task = db.query(ResourceTask).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).one()

    assert item is None
    assert task.status == "error"
    assert "quality" in task.error_msg.lower()


def test_agent_failure_is_retried_up_to_three_attempts():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    FlakyDocAgent.attempts = 0

    with Session(engine) as db:
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()

        _run_generation(db, FlakyDocAgent)

        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).one()

    assert FlakyDocAgent.attempts == 3
    assert item.status == "published"


def test_regenerated_resource_archives_previous_version_and_increments_version():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            title="旧版讲解",
            content="旧内容",
            status="published",
            version=1,
        ))
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()

        _run_generation(db, DummyDocAgent)

        items = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).order_by(ResourceItem.version).all()

    assert [item.status for item in items] == ["archived", "published"]
    assert [item.version for item in items] == [1, 2]


def test_empty_knowledge_recall_stops_generation_with_error():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()

        _run_generation(db, DummyDocAgent, chunks=[])

        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).first()
        task = db.query(ResourceTask).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).one()

    assert item is None
    assert task.status == "error"
    assert "知识库" in task.error_msg
