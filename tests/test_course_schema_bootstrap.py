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
