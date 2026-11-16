"""生成资源与学习数据严格按用户隔离的回归测试。

语义约定：
- 用户态资源查询严格 `user_id == 当前用户`，历史 `user_id IS NULL` 资源不再对所有用户可见；
- `user_id=None` 仅保留给内部/迁移调用（查询不带归属过滤）；
- 启动回填 `bootstrap_multi_course` 会把无归属且未归档的资源置为 `archived`。
"""

import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.assessment import ResourceLearningEvent
from app.models.knowledge_point import CourseKnowledgePoint  # noqa: F401  (建表注册)
from app.models.resource import ResourceItem
from app.services.course_bootstrap import bootstrap_multi_course
from app.services.resource import (
    get_node_resources,
    get_resource_by_id,
    record_resource_learning_event,
)


def _resource(**overrides) -> ResourceItem:
    defaults = dict(
        knowledge_node_id="n1",
        course_id=1,
        resource_type="doc",
        title="doc",
        content="content",
        status="published",
    )
    defaults.update(overrides)
    return ResourceItem(**defaults)


def test_user_only_sees_own_generated_resources():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            _resource(user_id=1, title="A"),
            _resource(user_id=2, title="B"),
            _resource(user_id=None, title="legacy"),
        ])
        db.commit()

        items = get_node_resources(db, "n1", 1, user_id=1)

    assert [item["title"] for item in items] == ["A"]


def test_two_users_same_course_cannot_see_each_other_resources():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            _resource(user_id=1, title="A"),
            _resource(user_id=2, title="B"),
        ])
        db.commit()

        user_a_items = get_node_resources(db, "n1", 1, user_id=1)
        user_b_items = get_node_resources(db, "n1", 1, user_id=2)

    assert [item["title"] for item in user_a_items] == ["A"]
    assert [item["title"] for item in user_b_items] == ["B"]


def test_bootstrap_archives_legacy_null_owner_resources():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine, expire_on_commit=False) as db:
        owned = _resource(user_id=1, title="owned")
        legacy = _resource(user_id=None, title="legacy")
        db.add_all([owned, legacy])
        db.commit()

        first = bootstrap_multi_course(db)
        second = bootstrap_multi_course(db)

        db.refresh(owned)
        db.refresh(legacy)

    assert first["archived_legacy_resources"] == 1
    assert second["archived_legacy_resources"] == 0
    assert legacy.status == "archived"
    assert owned.status == "published"


def test_learning_event_rejects_null_owner_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        resource = _resource(user_id=None)
        db.add(resource)
        db.commit()

        result = record_resource_learning_event(
            db,
            user_id=1,
            resource_id=resource.id,
            event_type="viewed",
        )

        event_count = db.query(ResourceLearningEvent).count()

    assert result["status"] == "not_found"
    assert event_count == 0


def test_get_resource_by_id_is_scoped_to_owner():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        owned = _resource(user_id=1, title="A")
        other = _resource(user_id=2, title="B")
        db.add_all([owned, other])
        db.commit()

        own_item = get_resource_by_id(db, owned.id, 1)
        other_item = get_resource_by_id(db, other.id, 1)
        other_owner_item = get_resource_by_id(db, other.id, 2)

    assert own_item is not None and own_item["title"] == "A"
    assert other_item is None
    assert other_owner_item is not None and other_owner_item["title"] == "B"
