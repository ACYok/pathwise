"""首次登录引导状态测试：next_action 优先级、active_course_id 选择与 API 响应。"""

import sys
from datetime import datetime, timedelta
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
from app.models.student_profile import Course, StudentProfile
from app.models.user import User
from app.services.onboarding import get_onboarding_status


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


def make_user(db: Session, username: str) -> User:
    user = User(username=username, hashed_password="x")
    db.add(user)
    db.commit()
    return user


def complete_profile(db: Session, user: User) -> None:
    db.add(StudentProfile(user_id=user.id, status="completed"))
    db.commit()


def add_discover_course(db: Session, name: str = "机器学习") -> Course:
    course = Course(name=name, visibility="public", status="published")
    db.add(course)
    db.commit()
    return course


def enroll(db: Session, user: User, course: Course, **kwargs) -> StudentCourseEnrollment:
    enrollment = StudentCourseEnrollment(
        user_id=user.id,
        course_id=course.id,
        role="learner",
        status=kwargs.pop("status", "active"),
        **kwargs,
    )
    db.add(enrollment)
    db.commit()
    return enrollment


# ---- next_action 优先级 ----


def test_next_action_complete_profile_when_profile_incomplete(db: Session):
    # 画像未完成优先，即使发现页有课也先引导补全画像
    new_user = make_user(db, "new_user")
    add_discover_course(db)
    assert get_onboarding_status(db, new_user.id)["next_action"] == "complete_profile"


def test_next_action_browse_courses_when_no_enrollment(db: Session):
    # 画像完成、无选课、发现页有课 → browse_courses
    profiled = make_user(db, "profiled")
    complete_profile(db, profiled)
    add_discover_course(db)
    assert get_onboarding_status(db, profiled.id)["next_action"] == "browse_courses"


def test_next_action_create_course_when_no_courses_at_all(db: Session):
    # 画像完成、无选课、发现页无课 → create_course
    lonely = make_user(db, "lonely")
    complete_profile(db, lonely)
    assert get_onboarding_status(db, lonely.id)["next_action"] == "create_course"


def test_next_action_go_dashboard_when_enrolled(db: Session):
    # 画像完成、有 active 选课 → go_dashboard
    learner = make_user(db, "learner")
    complete_profile(db, learner)
    course = add_discover_course(db, "深度学习")
    enroll(db, learner, course)
    assert get_onboarding_status(db, learner.id)["next_action"] == "go_dashboard"


# ---- 统计字段 ----


def test_status_counts_profile_enrolled_and_discover(db: Session):
    user = make_user(db, "counter")

    status = get_onboarding_status(db, user.id)
    assert status["profile_complete"] is False
    assert status["enrolled_course_count"] == 0
    assert status["discover_course_count"] == 0
    assert status["active_course_id"] is None

    complete_profile(db, user)
    course_a = add_discover_course(db, "课A")
    add_discover_course(db, "课B")
    enroll(db, user, course_a)

    status = get_onboarding_status(db, user.id)
    assert status["profile_complete"] is True
    assert status["discover_course_count"] == 2
    assert status["enrolled_course_count"] == 1


def test_discover_count_only_counts_public_published(db: Session):
    user = make_user(db, "user")
    complete_profile(db, user)
    db.add_all(
        [
            Course(name="公开已发布", visibility="public", status="published"),
            Course(name="私密草稿", visibility="private", status="draft"),
            Course(name="公开草稿", visibility="public", status="draft"),
            Course(name="已归档", visibility="public", status="archived"),
        ]
    )
    db.commit()

    assert get_onboarding_status(db, user.id)["discover_course_count"] == 1


def test_enrolled_count_only_counts_active(db: Session):
    user = make_user(db, "user")
    complete_profile(db, user)
    course_a = add_discover_course(db, "课A")
    course_b = add_discover_course(db, "课B")
    enroll(db, user, course_a)
    enroll(db, user, course_b, status="left")

    status = get_onboarding_status(db, user.id)
    assert status["enrolled_course_count"] == 1
    assert status["active_course_id"] == course_a.id


# ---- active_course_id ----


def test_active_course_id_prefers_latest_last_accessed(db: Session):
    user = make_user(db, "user")
    complete_profile(db, user)
    older = add_discover_course(db, "较早访问")
    newer = add_discover_course(db, "最近访问")
    now = datetime(2026, 11, 17, 12, 0, 0)

    enroll(db, user, older, last_accessed_at=now - timedelta(days=3))
    enroll(db, user, newer, last_accessed_at=now)

    assert get_onboarding_status(db, user.id)["active_course_id"] == newer.id


def test_active_course_id_falls_back_to_latest_enrolled_at(db: Session):
    user = make_user(db, "user")
    complete_profile(db, user)
    first = add_discover_course(db, "先选")
    second = add_discover_course(db, "后选")
    base = datetime(2026, 11, 1, 8, 0, 0)

    enroll(db, user, first, enrolled_at=base)
    enroll(db, user, second, enrolled_at=base + timedelta(days=2))

    assert get_onboarding_status(db, user.id)["active_course_id"] == second.id


def test_active_course_id_any_accessed_beats_unaccessed(db: Session):
    """只要存在带 last_accessed_at 的选课，就取其中最近的一门，不回退 enrolled_at。"""
    user = make_user(db, "user")
    complete_profile(db, user)
    accessed = add_discover_course(db, "访问过但先选")
    unaccessed = add_discover_course(db, "后选未访问")
    base = datetime(2026, 11, 1, 8, 0, 0)

    enroll(db, user, accessed, enrolled_at=base, last_accessed_at=base + timedelta(days=1))
    enroll(db, user, unaccessed, enrolled_at=base + timedelta(days=10))

    assert get_onboarding_status(db, user.id)["active_course_id"] == accessed.id


# ---- API 层 ----


def _api_client(monkeypatch, db: Session, user: User) -> TestClient:
    from app.api import onboarding as onboarding_api

    app = FastAPI()
    app.include_router(onboarding_api.router)
    app.dependency_overrides[onboarding_api.get_db] = lambda: db
    monkeypatch.setattr(onboarding_api.auth_service, "get_current_user", lambda token, db: user)
    return TestClient(app)


def test_onboarding_status_api_returns_unified_response(db: Session, monkeypatch):
    user = make_user(db, "api_user")
    client = _api_client(monkeypatch, db, user)

    response = client.get("/api/onboarding/status", headers={"Authorization": "Bearer test"})

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["message"] == "ok"
    assert body["data"]["profile_complete"] is False
    assert body["data"]["next_action"] == "complete_profile"
    assert body["data"]["active_course_id"] is None
