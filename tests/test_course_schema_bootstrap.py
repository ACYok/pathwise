import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import Base
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.learning_path import LearningPath
from app.models.student_profile import Course
from app.models.user import User
from app.services import course_bootstrap
from app.services.course_bootstrap import bootstrap_multi_course


def make_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_bootstrap_backfills_owner_and_enrollment_idempotently():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    # expire_on_commit=False：断言在 with 块外访问已提交对象属性（brief 原文写法）
    with Session(engine, expire_on_commit=False) as db:
        admin = User(username="admin", hashed_password="x", role="admin")
        learner = User(username="learner", hashed_password="x")
        course = Course(name="ML", status="active")
        db.add_all([admin, learner, course])
        db.flush()
        db.add(LearningPath(user_id=learner.id, course_id=course.id, status="active"))
        db.commit()

        first = bootstrap_multi_course(db)
        second = bootstrap_multi_course(db)

        db.refresh(course)
        enrollment = db.query(StudentCourseEnrollment).filter_by(
            user_id=learner.id, course_id=course.id
        ).one()

    assert course.owner_user_id == admin.id
    assert (course.visibility, course.status) == ("public", "published")
    assert enrollment.role == "learner"
    assert first["enrollments_created"] == 1
    assert second["enrollments_created"] == 0


def test_course_defaults_to_private_draft():
    with make_session() as db:
        course = Course(name="New Course")
        db.add(course)
        db.commit()
        db.refresh(course)

    assert course.owner_user_id is None
    assert (course.visibility, course.status) == ("private", "draft")


def test_bootstrap_creates_system_owner_when_no_admin():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        course = Course(name="ML", status="active")
        db.add(course)
        db.commit()

        result = bootstrap_multi_course(db)

        db.refresh(course)
        system = db.query(User).filter_by(username="system").one()

    assert system.role == "admin"
    assert system.is_active is False
    assert course.owner_user_id == system.id
    assert (course.visibility, course.status) == ("public", "published")
    assert result["courses_owned"] == 1


def test_bootstrap_marks_configured_admin_usernames(monkeypatch):
    monkeypatch.setattr(settings, "admin_usernames", "boss1, boss2")
    with make_session() as db:
        boss = User(username="boss1", hashed_password="x")
        stranger = User(username="stranger", hashed_password="x")
        db.add_all([boss, stranger])
        db.commit()

        result = bootstrap_multi_course(db)

        db.refresh(boss)
        db.refresh(stranger)

    assert boss.role == "admin"
    assert stranger.role == "student"
    assert result["admin_marked"] == 1


def test_bootstrap_recovers_from_concurrent_enrollment_insert(monkeypatch):
    """多进程同时启动：预读快照之后再被其他进程插入同一条选课记录时不得崩溃。"""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        owner = User(username="owner", hashed_password="x")
        db.add(owner)
        db.flush()
        course = Course(name="ML", owner_user_id=owner.id, visibility="public", status="published")
        db.add(course)
        db.flush()
        db.add(LearningPath(user_id=owner.id, course_id=course.id, status="active"))
        db.add(
            StudentCourseEnrollment(
                user_id=owner.id, course_id=course.id, role="learner", status="active"
            )
        )
        db.commit()

        # 模拟并发进程在预读之后插入：预读结果为空，实际已存在同名唯一键记录
        monkeypatch.setattr(course_bootstrap, "_existing_enrollments", lambda db: {})

        result = bootstrap_multi_course(db)
        enrollments = db.query(StudentCourseEnrollment).filter_by(
            user_id=owner.id, course_id=course.id
        ).all()

    assert len(enrollments) == 1
    assert enrollments[0].role == "owner"  # 冲突后回读，按课程归属修正角色
    assert result["enrollments_created"] == 0


def test_bootstrap_recovers_from_concurrent_system_user_insert(monkeypatch):
    """多进程同时启动：system 账号被其他进程抢先创建时复用已有账号而不是崩溃。"""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        system = User(username="system", hashed_password="x", role="student", is_active=True)
        course = Course(name="ML", status="active")
        db.add_all([system, course])
        db.commit()

        real_find = course_bootstrap._find_user_by_username
        calls = {"count": 0}

        def find_after_first_miss(db_session, username):
            calls["count"] += 1
            if calls["count"] == 1:
                return None  # 首次预读未命中，模拟并发插入前的窗口
            return real_find(db_session, username)

        monkeypatch.setattr(course_bootstrap, "_find_user_by_username", find_after_first_miss)

        result = bootstrap_multi_course(db)
        db.refresh(course)
        system = db.query(User).filter_by(username="system").one()

    assert result["courses_owned"] == 1
    assert course.owner_user_id == system.id
    assert (system.role, system.is_active) == ("admin", False)
