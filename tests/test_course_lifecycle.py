"""课程生命周期测试：发布 / 撤回 / 归档 / 恢复 / 归档列表 / 就绪校验 / 信息更新。"""

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.course_material import CourseKnowledgeBase, CourseMaterial
from app.models.student_profile import Course
from app.models.user import User
from app.services.course import (
    archive_course,
    enroll_course,
    get_course_readiness,
    list_archived_courses,
    list_discover_courses,
    list_my_courses,
    publish_course,
    restore_course,
    unpublish_course,
    update_course,
)
from app.services.course_access import get_accessible_course

MISSING_ALL = {"knowledge_base", "processed_material", "knowledge_graph"}


@pytest.fixture
def db() -> Session:
    # StaticPool + check_same_thread=False：API 层测试中 FastAPI 路由在线程池执行
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    yield session
    session.close()


@pytest.fixture
def actors(db: Session) -> dict[str, User]:
    users = {
        "owner": User(username="owner", hashed_password="x"),
        "learner": User(username="learner", hashed_password="x"),
        "other": User(username="other", hashed_password="x"),
        "admin": User(username="admin", hashed_password="x", role="admin"),
    }
    db.add_all(users.values())
    db.commit()
    return users


@pytest.fixture
def owner(actors: dict[str, User]) -> User:
    return actors["owner"]


@pytest.fixture
def learner(actors: dict[str, User]) -> User:
    return actors["learner"]


@pytest.fixture
def course(db: Session, owner: User) -> Course:
    course = Course(name="机器学习", description="基础课程", owner_user_id=owner.id, visibility="private", status="draft")
    db.add(course)
    db.commit()
    return course


@pytest.fixture
def empty_graph(monkeypatch) -> None:
    monkeypatch.setattr("app.services.course.get_graph_data", lambda *args, **kwargs: {"nodes": [], "edges": []})


@pytest.fixture
def graph_with_nodes(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.course.get_graph_data",
        lambda *args, **kwargs: {"nodes": [{"id": "linear-regression"}], "edges": []},
    )


def enroll(db: Session, user: User, course: Course, status: str = "active") -> StudentCourseEnrollment:
    enrollment = StudentCourseEnrollment(user_id=user.id, course_id=course.id, role="learner", status=status)
    db.add(enrollment)
    db.commit()
    return enrollment


def make_content_ready(db: Session, course: Course) -> None:
    """补齐发布所需内容：知识库 + 一条 completed 教材（图节点由 fixture 打桩）。"""
    kb = CourseKnowledgeBase(course_id=course.id, name=f"知识库{course.id}", status="ready")
    db.add(kb)
    db.flush()
    db.add(
        CourseMaterial(
            course_id=course.id,
            knowledge_base_id=kb.id,
            file_name="教材.pdf",
            file_path="/storage/教材.pdf",
            file_type="pdf",
            status="completed",
        )
    )
    db.commit()


def publish_ready(db: Session, owner: User, course: Course) -> dict:
    make_content_ready(db, course)
    result = publish_course(db, owner.id, course.id)
    assert result["status"] == "ok"
    return result


# ---- Task 4 核心用例 ----

def test_publish_requires_materials_and_graph(db: Session, owner: User, course: Course, empty_graph):
    result = publish_course(db, owner.id, course.id)
    assert result["status"] == "not_ready"
    assert set(result["missing"]) == MISSING_ALL


def test_unpublish_keeps_enrolled_learner_access_and_hides_from_discover(
    db: Session, owner: User, learner: User, course: Course, graph_with_nodes
):
    publish_ready(db, owner, course)
    enroll_course(db, learner.id, course.id)

    result = unpublish_course(db, owner.id, course.id)
    assert result["status"] == "ok"
    assert (course.visibility, course.status) == ("private", "draft")

    assert get_accessible_course(db, learner.id, course.id) is not None
    assert list_discover_courses(db, learner.id)["items"] == []


def test_archive_hides_from_my_courses_but_learner_can_still_learn(
    db: Session, owner: User, learner: User, course: Course, graph_with_nodes
):
    publish_ready(db, owner, course)
    enroll_course(db, learner.id, course.id)

    result = archive_course(db, owner.id, course.id)
    assert result["status"] == "ok"

    assert course.id not in [item["id"] for item in list_my_courses(db, learner.id)]
    assert get_accessible_course(db, learner.id, course.id) is not None


# ---- 就绪校验 ----

def test_readiness_missing_everything(db: Session, course: Course, empty_graph):
    readiness = get_course_readiness(db, course.id)
    assert readiness["has_knowledge_base"] is False
    assert readiness["processed_material_count"] == 0
    assert readiness["graph_node_count"] == 0
    assert readiness["ready"] is False
    assert set(readiness["missing"]) == MISSING_ALL


def test_readiness_ready_with_content(db: Session, course: Course, graph_with_nodes):
    make_content_ready(db, course)
    readiness = get_course_readiness(db, course.id)
    assert readiness["has_knowledge_base"] is True
    assert readiness["processed_material_count"] == 1
    assert readiness["graph_node_count"] == 1
    assert readiness["ready"] is True
    assert readiness["missing"] == []


def test_readiness_graph_exception_counts_as_zero(db: Session, course: Course, monkeypatch):
    def broken_graph(*args, **kwargs):
        raise RuntimeError("neo4j down")

    monkeypatch.setattr("app.services.course.get_graph_data", broken_graph)
    make_content_ready(db, course)

    readiness = get_course_readiness(db, course.id)
    assert readiness["graph_node_count"] == 0
    assert readiness["ready"] is False
    assert readiness["missing"] == ["knowledge_graph"]


def test_readiness_ignores_non_completed_materials(db: Session, course: Course, empty_graph):
    kb = CourseKnowledgeBase(course_id=course.id, name="知识库", status="ready")
    db.add(kb)
    db.flush()
    db.add(
        CourseMaterial(
            course_id=course.id,
            knowledge_base_id=kb.id,
            file_name="草稿.pdf",
            file_path="/storage/草稿.pdf",
            file_type="pdf",
            status="uploaded",
        )
    )
    db.commit()

    readiness = get_course_readiness(db, course.id)
    assert readiness["processed_material_count"] == 0
    assert readiness["missing"] == ["processed_material", "knowledge_graph"]


# ---- 发布 / 撤回 ----

def test_publish_sets_public_published_and_is_idempotent(
    db: Session, owner: User, course: Course, graph_with_nodes
):
    first = publish_ready(db, owner, course)
    assert (course.visibility, course.status) == ("public", "published")
    assert first["course"]["visibility"] == "public"

    second = publish_course(db, owner.id, course.id)
    assert second["status"] == "ok"
    assert (course.visibility, course.status) == ("public", "published")


def test_publish_and_unpublish_permission_denied(db: Session, actors: dict[str, User], course: Course):
    learner, other, admin = actors["learner"], actors["other"], actors["admin"]

    for user in (learner, other):
        assert publish_course(db, user.id, course.id)["status"] == "not_found"
        assert unpublish_course(db, user.id, course.id)["status"] == "not_found"

    assert publish_course(db, admin.id, 99999)["status"] == "not_found"
    assert publish_course(db, 99999, course.id)["status"] == "not_found"


def test_publish_rejects_archived_course_until_restored(
    db: Session, owner: User, course: Course, graph_with_nodes
):
    publish_ready(db, owner, course)
    archive_course(db, owner.id, course.id)

    result = publish_course(db, owner.id, course.id)

    assert result["status"] == "invalid_operation"
    assert (course.visibility, course.status) == ("private", "archived")


def test_publish_clears_stale_archive_backup(
    db: Session, owner: User, course: Course, graph_with_nodes
):
    course.previous_visibility = "private"
    course.previous_status = "archived"
    db.commit()

    result = publish_ready(db, owner, course)

    assert result["status"] == "ok"
    assert course.previous_visibility is None
    assert course.previous_status is None


# ---- 归档 / 恢复 ----

def test_archive_restore_round_trip_and_idempotent(
    db: Session, owner: User, course: Course, graph_with_nodes
):
    publish_ready(db, owner, course)

    archived = archive_course(db, owner.id, course.id)
    assert archived["status"] == "ok"
    assert (course.visibility, course.status) == ("private", "archived")
    assert (course.previous_visibility, course.previous_status) == ("public", "published")

    restored = restore_course(db, owner.id, course.id)
    assert restored["status"] == "ok"
    assert (course.visibility, course.status) == ("public", "published")
    assert course.previous_visibility is None
    assert course.previous_status is None

    # 重复恢复：不报错，返回明确状态
    again = restore_course(db, owner.id, course.id)
    assert again["status"] == "not_archived"
    assert (course.visibility, course.status) == ("public", "published")

    # 归档 → 恢复可重复循环
    archive_course(db, owner.id, course.id)
    restore_course(db, owner.id, course.id)
    assert (course.visibility, course.status) == ("public", "published")


def test_archive_restores_private_published_state(db: Session, owner: User, course: Course):
    course.visibility = "private"
    course.status = "published"
    db.commit()

    archive_course(db, owner.id, course.id)
    restore_course(db, owner.id, course.id)
    assert (course.visibility, course.status) == ("private", "published")


def test_archive_twice_returns_already_archived(db: Session, owner: User, course: Course):
    archive_course(db, owner.id, course.id)
    result = archive_course(db, owner.id, course.id)
    assert result["status"] == "already_archived"
    assert (course.visibility, course.status) == ("private", "archived")


def test_archive_and_restore_permission_denied(
    db: Session, actors: dict[str, User], course: Course, graph_with_nodes
):
    owner, learner, other = actors["owner"], actors["learner"], actors["other"]
    publish_ready(db, owner, course)

    for user in (learner, other):
        assert archive_course(db, user.id, course.id)["status"] == "not_found"

    archive_course(db, owner.id, course.id)
    for user in (learner, other):
        assert restore_course(db, user.id, course.id)["status"] == "not_found"
    assert (course.visibility, course.status) == ("private", "archived")


def test_list_archived_courses(db: Session, actors: dict[str, User], graph_with_nodes):
    owner, other, learner, admin = actors["owner"], actors["other"], actors["learner"], actors["admin"]
    own_archived = Course(name="我的归档", owner_user_id=owner.id, visibility="public", status="archived")
    other_archived = Course(name="他人归档", owner_user_id=other.id, visibility="public", status="archived")
    own_active = Course(name="我的发布", owner_user_id=owner.id, visibility="public", status="published")
    db.add_all([own_archived, other_archived, own_active])
    db.commit()

    owner_list = list_archived_courses(db, owner.id)
    assert [item["id"] for item in owner_list] == [own_archived.id]
    assert owner_list[0]["is_owner"] is True

    other_list = list_archived_courses(db, other.id)
    assert [item["id"] for item in other_list] == [other_archived.id]

    admin_list = list_archived_courses(db, admin.id)
    assert {item["id"] for item in admin_list} == {own_archived.id, other_archived.id}

    assert list_archived_courses(db, learner.id) == []
    assert list_archived_courses(db, 99999) == []


# ---- 信息更新（规格 5.1 补漏） ----

def test_update_course_by_owner(db: Session, owner: User, course: Course):
    result = update_course(db, owner.id, course.id, name="新名称", description="新简介")
    assert result["status"] == "ok"
    assert result["course"]["name"] == "新名称"
    assert result["course"]["description"] == "新简介"

    # 只更新简介
    result = update_course(db, owner.id, course.id, description="只改简介")
    assert result["course"]["name"] == "新名称"
    assert result["course"]["description"] == "只改简介"

    # 什么都不改也返回当前值
    result = update_course(db, owner.id, course.id)
    assert result["status"] == "ok"
    assert result["course"]["name"] == "新名称"


def test_update_course_permission_denied(
    db: Session, actors: dict[str, User], owner: User, course: Course, graph_with_nodes
):
    learner, other, admin = actors["learner"], actors["other"], actors["admin"]

    # 其他普通用户无权改私有课
    result = update_course(db, other.id, course.id, name="篡改")
    assert result == {"error": "课程不存在或无权操作", "status": "not_found"}

    # 已选课的学习者也无权改
    publish_ready(db, owner, course)
    enroll_course(db, learner.id, course.id)
    result = update_course(db, learner.id, course.id, name="篡改")
    assert result == {"error": "课程不存在或无权操作", "status": "not_found"}

    # 管理员可以改
    result = update_course(db, admin.id, course.id, name="管理员改名")
    assert result["status"] == "ok"
    assert result["course"]["name"] == "管理员改名"


# ---- API 层（路由顺序 / 错误映射） ----

def _api_client(monkeypatch, db: Session, user: User) -> TestClient:
    from app.api import courses as courses_api

    app = FastAPI()
    app.include_router(courses_api.router)
    app.dependency_overrides[courses_api.get_db] = lambda: db
    monkeypatch.setattr(courses_api.auth_service, "get_current_user", lambda token, db: user)
    return TestClient(app)


AUTH_HEADERS = {"Authorization": "Bearer test"}


def test_update_api_owner_ok_others_404(db: Session, actors: dict[str, User], monkeypatch):
    owner, learner, other = actors["owner"], actors["learner"], actors["other"]
    course = Course(name="原名称", owner_user_id=owner.id, visibility="public", status="published")
    db.add(course)
    db.commit()
    enroll(db, learner, course)

    owner_client = _api_client(monkeypatch, db, owner)
    response = owner_client.put(
        f"/api/courses/{course.id}", json={"name": "改名称", "description": "改简介"}, headers=AUTH_HEADERS
    )
    assert response.status_code == 200
    assert response.json()["data"]["course"]["name"] == "改名称"

    for user in (other, learner):
        client = _api_client(monkeypatch, db, user)
        response = client.put(f"/api/courses/{course.id}", json={"name": "篡改"}, headers=AUTH_HEADERS)
        assert response.status_code == 404


def test_publish_api_not_ready_returns_400(
    db: Session, owner: User, course: Course, monkeypatch, empty_graph
):
    client = _api_client(monkeypatch, db, owner)
    response = client.post(f"/api/courses/{course.id}/publish", headers=AUTH_HEADERS)
    assert response.status_code == 400
    assert "未就绪" in response.json()["detail"]


def test_publish_api_rejects_archived_course_with_400(
    db: Session, owner: User, monkeypatch
):
    archived = Course(
        name="归档课", owner_user_id=owner.id, visibility="private", status="archived"
    )
    db.add(archived)
    db.commit()

    client = _api_client(monkeypatch, db, owner)
    response = client.post(f"/api/courses/{archived.id}/publish", headers=AUTH_HEADERS)

    assert response.status_code == 400
    assert "恢复" in response.json()["detail"]


def test_archived_route_not_swallowed_by_course_id(
    db: Session, actors: dict[str, User], monkeypatch
):
    owner = actors["owner"]
    archived = Course(name="归档课", owner_user_id=owner.id, visibility="public", status="archived")
    db.add(archived)
    db.commit()

    client = _api_client(monkeypatch, db, owner)
    response = client.get("/api/courses/archived", headers=AUTH_HEADERS)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["data"]] == [archived.id]
