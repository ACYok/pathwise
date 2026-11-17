"""课程权限判定测试：覆盖 owner / admin / 选课学生 / 其他用户的读写权限矩阵。"""

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.student_profile import Course
from app.models.user import User
from app.services.course_access import (
    get_accessible_course,
    has_active_enrollment,
    is_admin,
    require_course_access,
    require_course_learning_access,
)


@pytest.fixture
def db() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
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
def private_course(db: Session, actors: dict[str, User]) -> Course:
    course = Course(name="私有课", owner_user_id=actors["owner"].id, visibility="private", status="draft")
    db.add(course)
    db.commit()
    return course


def enroll(db: Session, user: User, course: Course, status: str = "active") -> StudentCourseEnrollment:
    enrollment = StudentCourseEnrollment(user_id=user.id, course_id=course.id, role="learner", status=status)
    db.add(enrollment)
    db.commit()
    return enrollment


def make_course(
    db: Session,
    actors: dict[str, User],
    visibility: str,
    status: str,
) -> Course:
    course = Course(name="课程", owner_user_id=actors["owner"].id, visibility=visibility, status=status)
    db.add(course)
    db.commit()
    return course


def test_private_course_is_visible_only_to_owner_and_admin(db: Session, actors: dict[str, User], private_course: Course):
    assert get_accessible_course(db, actors["owner"].id, private_course.id) is not None
    assert get_accessible_course(db, actors["admin"].id, private_course.id) is not None
    assert get_accessible_course(db, actors["other"].id, private_course.id) is None
    assert get_accessible_course(db, actors["other"].id, private_course.id, write=True) is None


def test_enrolled_learner_keeps_read_access_after_course_unpublished(
    db: Session, actors: dict[str, User], private_course: Course
):
    enroll(db, actors["learner"], private_course)
    assert get_accessible_course(db, actors["learner"].id, private_course.id) is not None
    assert get_accessible_course(db, actors["learner"].id, private_course.id, write=True) is None


@pytest.mark.parametrize(
    ("visibility", "status"),
    [("public", "draft"), ("public", "archived"), ("private", "published")],
)
def test_other_user_cannot_read_unpublished_or_private_course(
    db: Session, actors: dict[str, User], visibility: str, status: str
):
    course = make_course(db, actors, visibility, status)
    assert get_accessible_course(db, actors["other"].id, course.id) is None


def test_public_published_course_is_readable_by_any_user(db: Session, actors: dict[str, User]):
    course = make_course(db, actors, "public", "published")
    assert get_accessible_course(db, actors["other"].id, course.id) is not None
    assert get_accessible_course(db, actors["other"].id, course.id, write=True) is None


def test_left_enrollment_grants_no_access(db: Session, actors: dict[str, User], private_course: Course):
    enroll(db, actors["learner"], private_course, status="left")
    assert get_accessible_course(db, actors["learner"].id, private_course.id) is None


def test_write_access_is_owner_and_admin_only(db: Session, actors: dict[str, User]):
    course = make_course(db, actors, "public", "published")
    enroll(db, actors["learner"], course)
    assert get_accessible_course(db, actors["owner"].id, course.id, write=True) is not None
    assert get_accessible_course(db, actors["admin"].id, course.id, write=True) is not None
    assert get_accessible_course(db, actors["learner"].id, course.id, write=True) is None
    assert get_accessible_course(db, actors["other"].id, course.id, write=True) is None


def test_owner_and_admin_keep_access_to_archived_course(db: Session, actors: dict[str, User]):
    course = make_course(db, actors, "public", "archived")
    assert get_accessible_course(db, actors["owner"].id, course.id) is not None
    assert get_accessible_course(db, actors["owner"].id, course.id, write=True) is not None
    assert get_accessible_course(db, actors["admin"].id, course.id, write=True) is not None


def test_unknown_user_or_course_returns_none(db: Session, actors: dict[str, User], private_course: Course):
    assert get_accessible_course(db, 99999, private_course.id) is None
    assert get_accessible_course(db, actors["owner"].id, 99999) is None


def test_require_course_access_returns_course_or_404(
    db: Session, actors: dict[str, User], private_course: Course
):
    course = require_course_access(db, actors["owner"].id, private_course.id)
    assert course.id == private_course.id

    with pytest.raises(HTTPException) as exc_info:
        require_course_access(db, actors["other"].id, private_course.id)
    assert exc_info.value.status_code == 404

    with pytest.raises(HTTPException) as exc_info:
        require_course_access(db, actors["owner"].id, 99999)
    assert exc_info.value.status_code == 404

    with pytest.raises(HTTPException) as exc_info:
        require_course_access(db, 99999, private_course.id)
    assert exc_info.value.status_code == 404


def test_is_admin(db: Session, actors: dict[str, User]):
    assert is_admin(actors["admin"]) is True
    assert is_admin(actors["learner"]) is False
    assert is_admin(None) is False


def test_has_active_enrollment(db: Session, actors: dict[str, User], private_course: Course):
    assert has_active_enrollment(db, actors["learner"].id, private_course.id) is False
    enroll(db, actors["learner"], private_course)
    assert has_active_enrollment(db, actors["learner"].id, private_course.id) is True
    enroll(db, actors["other"], private_course, status="left")
    assert has_active_enrollment(db, actors["other"].id, private_course.id) is False


# ---- 学习写权限：读取之上还必须 active 选课（owner/admin 除外） ----


def test_learning_access_grants_admin_owner_and_enrolled_learner(
    db: Session, actors: dict[str, User]
):
    course = make_course(db, actors, "public", "published")
    enroll(db, actors["learner"], course)

    assert require_course_learning_access(db, actors["admin"].id, course.id).id == course.id
    assert require_course_learning_access(db, actors["owner"].id, course.id).id == course.id
    assert require_course_learning_access(db, actors["learner"].id, course.id).id == course.id


def test_learning_access_denies_public_course_without_active_enrollment(
    db: Session, actors: dict[str, User]
):
    """public+published 课程对任意用户可读，但未选课不能进行学习写操作。"""
    course = make_course(db, actors, "public", "published")

    with pytest.raises(HTTPException) as exc_info:
        require_course_learning_access(db, actors["other"].id, course.id)
    assert exc_info.value.status_code == 404


def test_learning_access_denies_left_enrollment(db: Session, actors: dict[str, User]):
    course = make_course(db, actors, "public", "published")
    enroll(db, actors["learner"], course, status="left")

    with pytest.raises(HTTPException) as exc_info:
        require_course_learning_access(db, actors["learner"].id, course.id)
    assert exc_info.value.status_code == 404


def test_learning_access_denies_course_without_read_access(
    db: Session, actors: dict[str, User], private_course: Course
):
    """私有课程无读取权限时，学习写同样 404（读取判定先于选课判定）。"""
    with pytest.raises(HTTPException) as exc_info:
        require_course_learning_access(db, actors["other"].id, private_course.id)
    assert exc_info.value.status_code == 404


def test_learning_access_denies_unknown_user_or_course(
    db: Session, actors: dict[str, User], private_course: Course
):
    with pytest.raises(HTTPException) as exc_info:
        require_course_learning_access(db, 99999, private_course.id)
    assert exc_info.value.status_code == 404

    with pytest.raises(HTTPException) as exc_info:
        require_course_learning_access(db, actors["owner"].id, 99999)
    assert exc_info.value.status_code == 404
