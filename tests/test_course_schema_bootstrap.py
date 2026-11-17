import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import Base
from app.core.security import hash_password, verify_password
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.learning_path import LearningPath
from app.models.student_profile import Course
from app.models.user import User
from app.schemas.auth import UserLoginRequest
from app.services import auth as auth_service
from app.services import course_bootstrap
from app.services.course_bootstrap import bootstrap_multi_course


@pytest.fixture(autouse=True)
def disable_fixed_admin_by_default(monkeypatch):
    """既有用例默认关闭固定管理员，避免掩盖“无管理员”兜底分支；固定账号用例自行开启。"""
    monkeypatch.setattr(settings, "admin_account_password", "")


def _enable_fixed_admin(monkeypatch, password: str = "admin123456") -> None:
    monkeypatch.setattr(settings, "admin_account_username", "admin")
    monkeypatch.setattr(settings, "admin_account_email", "admin@admin.com")
    monkeypatch.setattr(settings, "admin_account_password", password)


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


def test_bootstrap_creates_fixed_admin_account(monkeypatch):
    """固定管理员：首次启动创建 admin 账号，后续启动复用且不重复建号。"""
    _enable_fixed_admin(monkeypatch)
    with make_session() as db:
        first = bootstrap_multi_course(db)
        second = bootstrap_multi_course(db)
        admin = db.query(User).filter_by(username="admin").one()
        db.refresh(admin)
        admin_count = db.query(User).filter_by(username="admin").count()

    assert first["admin_account"] == "created"
    assert second["admin_account"] == "ensured"
    assert admin_count == 1
    assert admin.role == "admin"
    assert admin.is_active is True
    assert admin.email == "admin@admin.com"
    assert verify_password("admin123456", admin.hashed_password)


def test_fixed_admin_can_login_with_email(monkeypatch):
    """固定管理员可通过邮箱 admin@admin.com + 配置密码登录。"""
    _enable_fixed_admin(monkeypatch)
    with make_session() as db:
        bootstrap_multi_course(db)
        tokens = auth_service.login_user(
            db, UserLoginRequest(account="admin@admin.com", password="admin123456")
        )

    assert tokens.access_token
    assert tokens.refresh_token


def test_bootstrap_repairs_fixed_admin_role_and_password(monkeypatch):
    """固定管理员被改坏（角色/密码/禁用）时，启动回填恢复为可登录状态。"""
    _enable_fixed_admin(monkeypatch)
    with make_session() as db:
        db.add(
            User(
                username="admin",
                email="admin@admin.com",
                hashed_password=hash_password("wrong-password"),
                role="student",
                is_active=False,
            )
        )
        db.commit()

        result = bootstrap_multi_course(db)
        admin = db.query(User).filter_by(username="admin").one()
        db.refresh(admin)
        restored = verify_password("admin123456", admin.hashed_password)
        old_rejected = verify_password("wrong-password", admin.hashed_password)

    assert result["admin_account"] == "ensured"
    assert admin.role == "admin"
    assert admin.is_active is True
    assert restored is True
    assert old_rejected is False
