"""课程服务核心测试：创建 / 选课 / 退课 / 我的课程 / 发现 / 详情。"""

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.learning_path import StudentCourseProgress
from app.models.student_profile import Course
from app.models.user import User
from app.services.course import (
    create_course,
    enroll_course,
    get_course_detail,
    list_discover_courses,
    list_my_courses,
    touch_course_access,
    unenroll_course,
)

COURSE_DICT_KEYS = {
    "id",
    "name",
    "description",
    "owner_user_id",
    "owner_name",
    "visibility",
    "status",
    "is_owner",
    "is_enrolled",
    "can_manage",
    "learner_count",
    "created_at",
    "updated_at",
    "progress_percent",
}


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
        "owner": User(username="owner", hashed_password="x", nickname="王老师"),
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
def public_course(db: Session, owner: User) -> Course:
    course = Course(name="公开课", owner_user_id=owner.id, visibility="public", status="published")
    db.add(course)
    db.commit()
    return course


def enroll(db: Session, user: User, course: Course, status: str = "active") -> StudentCourseEnrollment:
    enrollment = StudentCourseEnrollment(user_id=user.id, course_id=course.id, role="learner", status=status)
    db.add(enrollment)
    db.commit()
    return enrollment


# ---- Task 3 核心用例 ----


def test_creating_course_makes_owner_enrollment_and_keeps_it_private(db: Session, owner: User):
    result = create_course(db, owner.id, "图论", "基础图论")
    course = db.get(Course, result["id"])
    enrollment = db.query(StudentCourseEnrollment).filter_by(
        user_id=owner.id, course_id=course.id
    ).one()
    assert (course.visibility, course.status) == ("private", "draft")
    assert enrollment.role == "owner"


def test_discover_only_lists_published_public_courses(db: Session, owner: User, learner: User):
    # public+published / private+published / public+draft / public+archived
    db.add_all(
        [
            Course(name="公开课", owner_user_id=owner.id, visibility="public", status="published"),
            Course(name="私有已发布", owner_user_id=owner.id, visibility="private", status="published"),
            Course(name="公开草稿", owner_user_id=owner.id, visibility="public", status="draft"),
            Course(name="公开已归档", owner_user_id=owner.id, visibility="public", status="archived"),
        ]
    )
    db.commit()
    published = db.query(Course).filter_by(name="公开课").one()
    enroll(db, learner, published)

    data = list_discover_courses(db, learner.id)
    assert [item["name"] for item in data["items"]] == ["公开课"]
    assert data["items"][0]["learner_count"] == 1


def test_enroll_is_idempotent_and_unenroll_keeps_history(
    db: Session, learner: User, public_course: Course
):
    first = enroll_course(db, learner.id, public_course.id)
    second = enroll_course(db, learner.id, public_course.id)
    unenroll_course(db, learner.id, public_course.id)
    enrollment = db.query(StudentCourseEnrollment).filter_by(
        user_id=learner.id, course_id=public_course.id
    ).one()
    assert first["status"] == "ok"
    assert second["status"] == "already_enrolled"
    assert enrollment.status == "left"


# ---- 补充用例 ----


def test_my_courses_lists_owned_and_enrolled_but_excludes_archived(
    db: Session, actors: dict[str, User], public_course: Course
):
    owner, learner = actors["owner"], actors["learner"]
    other = Course(name="他人课", owner_user_id=actors["other"].id, visibility="public", status="published")
    draft = Course(name="我的草稿", owner_user_id=owner.id, visibility="private", status="draft")
    archived = Course(name="我的归档", owner_user_id=owner.id, visibility="public", status="archived")
    db.add_all([other, draft, archived])
    db.commit()
    enroll(db, learner, public_course)

    mine = list_my_courses(db, learner.id)
    assert [item["name"] for item in mine] == ["公开课"]
    assert mine[0]["is_enrolled"] is True
    assert mine[0]["is_owner"] is False

    owned = {item["name"]: item for item in list_my_courses(db, owner.id)}
    assert set(owned) == {"公开课", "我的草稿"}
    assert owned["我的草稿"]["is_owner"] is True
    assert owned["我的草稿"]["can_manage"] is True


def test_my_courses_keeps_enrolled_course_after_withdrawal(db: Session, owner: User, learner: User):
    course = Course(name="公开课", owner_user_id=owner.id, visibility="public", status="published")
    db.add(course)
    db.commit()
    enroll(db, learner, course)
    course.visibility = "private"
    course.status = "draft"
    db.commit()

    assert [item["name"] for item in list_my_courses(db, learner.id)] == ["公开课"]


def test_get_course_detail_returns_none_without_access(
    db: Session, actors: dict[str, User], owner: User
):
    private_course = Course(name="私有课", owner_user_id=owner.id, visibility="private", status="draft")
    db.add(private_course)
    db.commit()

    assert get_course_detail(db, actors["other"].id, private_course.id) is None
    assert get_course_detail(db, owner.id, private_course.id) is not None


def test_course_dict_fields_and_flags(db: Session, actors: dict[str, User], public_course: Course):
    detail = get_course_detail(db, actors["other"].id, public_course.id)
    assert detail is not None
    assert set(detail) == COURSE_DICT_KEYS
    assert detail["owner_name"] == "王老师"
    assert detail["is_owner"] is False
    assert detail["is_enrolled"] is False
    assert detail["can_manage"] is False
    assert detail["progress_percent"] == 0

    owner_detail = get_course_detail(db, actors["owner"].id, public_course.id)
    assert owner_detail is not None
    assert owner_detail["is_owner"] is True
    assert owner_detail["can_manage"] is True

    admin_detail = get_course_detail(db, actors["admin"].id, public_course.id)
    assert admin_detail is not None
    assert admin_detail["can_manage"] is True


def test_detail_touches_last_accessed_at(db: Session, learner: User, public_course: Course):
    enrollment = enroll(db, learner, public_course)
    assert enrollment.last_accessed_at is None

    get_course_detail(db, learner.id, public_course.id)
    db.refresh(enrollment)
    assert enrollment.last_accessed_at is not None


def test_touch_course_access_ignores_left_enrollment(db: Session, learner: User, public_course: Course):
    enrollment = enroll(db, learner, public_course, status="left")
    touch_course_access(db, learner.id, public_course.id)
    db.refresh(enrollment)
    assert enrollment.last_accessed_at is None


def test_enroll_rejects_private_or_unpublished_course(
    db: Session, actors: dict[str, User], owner: User
):
    cases = [("private", "published"), ("public", "draft"), ("public", "archived")]
    for visibility, status in cases:
        course = Course(
            name=f"{visibility}-{status}",
            owner_user_id=owner.id,
            visibility=visibility,
            status=status,
        )
        db.add(course)
    db.commit()

    for course in db.query(Course).all():
        result = enroll_course(db, actors["learner"].id, course.id)
        assert result == {"error": "课程不存在或未开放", "status": "not_found"}


def test_enroll_reactivates_left_enrollment(db: Session, learner: User, public_course: Course):
    enroll(db, learner, public_course, status="left")
    result = enroll_course(db, learner.id, public_course.id)
    assert result["status"] == "ok"
    rows = db.query(StudentCourseEnrollment).filter_by(
        user_id=learner.id, course_id=public_course.id
    ).all()
    assert len(rows) == 1
    assert rows[0].status == "active"


def test_owner_cannot_unenroll_own_course(db: Session, owner: User, public_course: Course):
    result = unenroll_course(db, owner.id, public_course.id)
    assert result == {"error": "课程创建者不能退出课程", "status": "invalid_operation"}


def test_unenroll_without_enrollment_returns_not_enrolled(
    db: Session, actors: dict[str, User], public_course: Course
):
    result = unenroll_course(db, actors["other"].id, public_course.id)
    assert result["status"] == "not_enrolled"


def test_discover_search_sort_and_pagination(db: Session, owner: User, learner: User):
    db.add_all(
        [
            Course(
                name="机器学习导论",
                description="机器学习基础",
                owner_user_id=owner.id,
                visibility="public",
                status="published",
            ),
            Course(
                name="深度学习",
                description="神经网络与深度学习",
                owner_user_id=owner.id,
                visibility="public",
                status="published",
            ),
        ]
    )
    db.commit()
    ml = db.query(Course).filter_by(name="机器学习导论").one()
    dl = db.query(Course).filter_by(name="深度学习").one()
    enroll(db, learner, ml)
    enroll(db, learner, dl)

    # 名称/简介搜索
    assert [item["name"] for item in list_discover_courses(db, learner.id, query="机器学习")["items"]] == [
        "机器学习导论"
    ]
    assert [item["name"] for item in list_discover_courses(db, learner.id, query="神经网络")["items"]] == [
        "深度学习"
    ]

    # learners 排序（先按选课数，再按 id 倒序），updated 排序
    extra_users = [User(username=f"extra-{i}", hashed_password="x") for i in range(2)]
    db.add_all(extra_users)
    db.commit()
    for extra in extra_users:
        enroll(db, extra, ml)
    data = list_discover_courses(db, learner.id, sort="learners")
    assert data["items"][0]["name"] == "机器学习导论"
    assert data["items"][0]["learner_count"] == 3
    assert [item["id"] for item in list_discover_courses(db, learner.id, sort="updated")["items"]] == [
        dl.id,
        ml.id,
    ]

    # 分页
    paged = list_discover_courses(db, learner.id, page=1, page_size=1)
    assert paged["total"] == 2
    assert len(paged["items"]) == 1
    assert paged["page"] == 1


def test_progress_percent_from_student_course_progress(
    db: Session, learner: User, public_course: Course
):
    enroll(db, learner, public_course)
    db.add(
        StudentCourseProgress(
            user_id=learner.id,
            course_id=public_course.id,
            completed_nodes_count=3,
            total_nodes_count=4,
        )
    )
    db.commit()

    detail = get_course_detail(db, learner.id, public_course.id)
    assert detail is not None
    assert detail["progress_percent"] == 75


def test_enroll_recovers_from_concurrent_unique_conflict(
    db: Session, learner: User, public_course: Course, monkeypatch
):
    from app.services import course as course_service

    # 模拟另一个并发请求已抢先写入 active 选课
    db.add(StudentCourseEnrollment(
        user_id=learner.id,
        course_id=public_course.id,
        role="learner",
        status="active",
    ))
    db.commit()

    real_get = course_service._get_enrollment
    calls = {"n": 0}

    def flaky_get(db_session, user_id, course_id):
        calls["n"] += 1
        # 第一次假装没查到，触发插入与唯一约束冲突；冲突后的回查走真实查询
        return None if calls["n"] == 1 else real_get(db_session, user_id, course_id)

    monkeypatch.setattr(course_service, "_get_enrollment", flaky_get)

    result = enroll_course(db, learner.id, public_course.id)

    assert result["status"] == "already_enrolled"
    assert calls["n"] >= 2
    rows = db.query(StudentCourseEnrollment).filter_by(
        user_id=learner.id, course_id=public_course.id
    ).all()
    assert len(rows) == 1
