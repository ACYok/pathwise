"""多课程启动回填：管理员标记、课程归属与选课记录。

应用启动时幂等执行；SQL 迁移只负责表结构，数据回填统一在此完成，
保证 SQLite 与 MySQL 语义一致。
"""

import secrets

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.assessment import CourseLearningAssessment
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.learning_path import LearningPath, StudentCourseProgress
from app.models.mastery import StudentKnowledgeMastery
from app.models.resource import ResourceItem
from app.models.student_profile import Course
from app.models.study_session import StudySession
from app.models.user import User

SYSTEM_USERNAME = "system"

# 直接携带 course_id 的业务表，作为历史选课回填的数据源
_ENROLLMENT_SOURCES: tuple[type, ...] = (
    LearningPath,
    StudentCourseProgress,
    StudentKnowledgeMastery,
    CourseLearningAssessment,
    StudySession,
)


def bootstrap_multi_course(db: Session) -> dict:
    """幂等回填多课程数据，返回各项处理数量。"""
    result = {
        "admin_account": "disabled",
        "admin_marked": 0,
        "courses_owned": 0,
        "enrollments_created": 0,
        "archived_legacy_resources": 0,
    }

    # 1. 确保固定管理员账号存在（账号/邮箱/密码取自配置），失败账密可随时恢复
    result["admin_account"] = _ensure_fixed_admin(db)

    # 2. 按配置把已存在用户标记为管理员
    result["admin_marked"] = _mark_configured_admins(db)

    # 3. 无管理员且有 owner 为空的课程时，创建内部 system 账号兜底
    admins = list(db.execute(select(User).where(User.role == "admin").order_by(User.id)).scalars())
    ownerless_courses = list(db.execute(select(Course).where(Course.owner_user_id.is_(None))).scalars())
    system_user: User | None = None
    if not admins and ownerless_courses:
        system_user = _ensure_system_admin(db)

    # 4. owner 为空的课程归第一个管理员（没有则 system），保持历史可见性
    first_admin = admins[0] if admins else system_user
    if first_admin is not None:
        for course in ownerless_courses:
            course.owner_user_id = first_admin.id
            course.visibility = "public"
            course.status = "published"
            result["courses_owned"] += 1
        db.flush()

    # 5. 从学习类业务表收集 (user_id, course_id) 去重写入选课记录
    result["enrollments_created"] = _backfill_enrollments(db)

    # 6. 归档历史无归属（user_id IS NULL）的生成资源，用户态查询严格按用户隔离
    result["archived_legacy_resources"] = _archive_legacy_null_owner_resources(db)

    db.commit()
    return result


def _archive_legacy_null_owner_resources(db: Session) -> int:
    """把无归属且未归档的生成资源置为 archived，返回本次归档数量（幂等，第二次为 0）。"""
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.user_id.is_(None),
            or_(ResourceItem.status.is_(None), ResourceItem.status != "archived"),
        )
    ).scalars().all()
    for item in items:
        item.status = "archived"
    return len(items)


def _ensure_fixed_admin(db: Session) -> str:
    """确保固定管理员账号可用，返回 created / ensured / disabled。

    账号、邮箱、密码取自配置；已存在时强制恢复为 admin + 启用 + 配置密码，
    保证演示账号始终可登录。密码为空表示关闭该机制。
    """
    username = (settings.admin_account_username or "").strip()
    email = (settings.admin_account_email or "").strip().lower()
    password = settings.admin_account_password or ""
    if not username or not password:
        return "disabled"

    user = _find_user_by_username(db, username)
    if user is None and email:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()

    if user is None:
        try:
            with db.begin_nested():
                user = User(
                    username=username,
                    email=email or None,
                    hashed_password=hash_password(password),
                    role="admin",
                    nickname="管理员",
                    is_active=True,
                )
                db.add(user)
                db.flush()
        except IntegrityError:
            # 多进程同时启动：另一进程已创建同账号，回读后继续修复
            user = _find_user_by_username(db, username)
            if user is None:
                raise
        status = "created"
    else:
        status = "ensured"

    user.role = "admin"
    user.is_active = True
    user.hashed_password = hash_password(password)
    if email and user.email != email:
        email_taken = db.execute(
            select(User.id).where(User.email == email, User.id != user.id)
        ).first()
        if email_taken is None:
            user.email = email
    return status


def _mark_configured_admins(db: Session) -> int:
    admin_usernames = settings.admin_username_list
    if not admin_usernames:
        return 0
    users = db.execute(select(User).where(User.username.in_(admin_usernames))).scalars().all()
    marked = 0
    for user in users:
        if user.role != "admin":
            user.role = "admin"
            marked += 1
    if marked:
        db.flush()  # SessionLocal 关闭 autoflush，标记结果需先落库再参与管理员查询
    return marked


def _find_user_by_username(db: Session, username: str) -> User | None:
    return db.execute(select(User).where(User.username == username)).scalar_one_or_none()


def _ensure_system_admin(db: Session) -> User:
    """创建或复用内部 system 账号（不可登录，随机密码）；并发抢先创建时回读复用。"""
    system = _find_user_by_username(db, SYSTEM_USERNAME)
    if system is None:
        try:
            with db.begin_nested():
                system = User(
                    username=SYSTEM_USERNAME,
                    hashed_password=hash_password(secrets.token_urlsafe(32)),
                    role="admin",
                    is_active=False,
                )
                db.add(system)
                db.flush()
        except IntegrityError:
            # 多进程同时启动：另一进程已创建同名账号，回读后复用
            system = _find_user_by_username(db, SYSTEM_USERNAME)
            if system is None:
                raise
    system.role = "admin"
    system.is_active = False
    return system


def _existing_enrollments(db: Session) -> dict[tuple[int, int], StudentCourseEnrollment]:
    """一次查询加载全部选课记录，按 (user_id, course_id) 建索引，避免逐条探测。"""
    return {
        (enrollment.user_id, enrollment.course_id): enrollment
        for enrollment in db.execute(select(StudentCourseEnrollment)).scalars()
    }


def _find_enrollment(db: Session, user_id: int, course_id: int) -> StudentCourseEnrollment | None:
    return db.execute(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.course_id == course_id,
        )
    ).scalar_one_or_none()


def _backfill_enrollments(db: Session) -> int:
    # 学习类业务表在启动 create_all 后必然存在，直接按 ORM 查询收集
    pairs: set[tuple[int, int]] = set()
    for model in _ENROLLMENT_SOURCES:
        rows = db.execute(
            select(model.user_id, model.course_id).where(model.user_id.is_not(None)).distinct()
        ).all()
        pairs.update((user_id, course_id) for user_id, course_id in rows)

    owners = {course.id: course.owner_user_id for course in db.execute(select(Course)).scalars()}
    existing = _existing_enrollments(db)
    created = 0
    for user_id, course_id in sorted(pairs):
        expected_role = "owner" if owners.get(course_id) == user_id else "learner"
        enrollment = existing.get((user_id, course_id))
        if enrollment is not None:
            if expected_role == "owner" and enrollment.role != "owner":
                enrollment.role = "owner"
            continue
        try:
            with db.begin_nested():
                db.add(
                    StudentCourseEnrollment(
                        user_id=user_id,
                        course_id=course_id,
                        role=expected_role,
                        status="active",
                    )
                )
                db.flush()
            created += 1
        except IntegrityError:
            # 并发进程已插入同一 (user_id, course_id)：回读后修正角色，不重复计数
            enrollment = _find_enrollment(db, user_id, course_id)
            if enrollment is not None and expected_role == "owner" and enrollment.role != "owner":
                enrollment.role = "owner"
    return created
