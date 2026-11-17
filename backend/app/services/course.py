"""课程服务核心：创建、选课、退课、我的课程、发现、详情与生命周期。

权限判定统一走 course_access；服务层返回字典或 None，由 API 层组装响应。
"""

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.course_enrollment import StudentCourseEnrollment
from app.models.course_material import CourseKnowledgeBase, CourseMaterial
from app.models.learning_path import StudentCourseProgress
from app.models.student_profile import Course
from app.models.user import User
from app.services.course_access import get_accessible_course, is_admin
from app.services.knowledge_graph import get_graph_data

ENROLL_ERROR_NOT_FOUND = "课程不存在或未开放"
OWNER_UNENROLL_ERROR = "课程创建者不能退出课程"
WRITE_ERROR_NOT_FOUND = "课程不存在或无权操作"
PUBLISH_NOT_READY_ERROR = "课程内容未就绪，暂不能发布"
PUBLISH_ARCHIVED_ERROR = "归档课程请先恢复后再发布"


def create_course(db: Session, user_id: int, name: str, description: str | None = None) -> dict:
    """创建课程：默认 private + draft，创建者自动成为 owner 选课。"""
    course = Course(
        name=name,
        description=description,
        owner_user_id=user_id,
        visibility="private",
        status="draft",
    )
    db.add(course)
    db.flush()
    db.add(
        StudentCourseEnrollment(
            user_id=user_id,
            course_id=course.id,
            role="owner",
            status="active",
        )
    )
    db.commit()
    return serialize_courses(db, user_id, [course])[0]


def _get_enrollment(db: Session, user_id: int, course_id: int) -> StudentCourseEnrollment | None:
    return db.execute(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.course_id == course_id,
        )
    ).scalar_one_or_none()


def enroll_course(db: Session, user_id: int, course_id: int) -> dict:
    """选课：仅公开 + 已发布课程可选，幂等；退课记录重新选课则复活。"""
    course = db.get(Course, course_id)
    if course is None or course.visibility != "public" or course.status != "published":
        return {"error": ENROLL_ERROR_NOT_FOUND, "status": "not_found"}

    enrollment = _get_enrollment(db, user_id, course_id)
    if enrollment is not None:
        if enrollment.status == "active":
            return {"status": "already_enrolled"}
        enrollment.status = "active"
    else:
        try:
            with db.begin_nested():
                db.add(
                    StudentCourseEnrollment(
                        user_id=user_id,
                        course_id=course_id,
                        role="learner",
                        status="active",
                    )
                )
                db.flush()
        except IntegrityError:
            # 并发请求已先插入同一 (user_id, course_id)：回读后按幂等语义处理
            enrollment = _get_enrollment(db, user_id, course_id)
            if enrollment is None:
                return {"error": "选课失败，请重试", "status": "error"}
            if enrollment.status == "active":
                return {"status": "already_enrolled"}
            enrollment.status = "active"
    db.commit()
    touch_course_access(db, user_id, course_id)
    return {"status": "ok"}


def unenroll_course(db: Session, user_id: int, course_id: int) -> dict:
    """退课：保留选课历史（status=left）；创建者不能退出自己的课程。"""
    course = get_accessible_course(db, user_id, course_id)
    if course is None:
        return {"error": ENROLL_ERROR_NOT_FOUND, "status": "not_found"}
    if course.owner_user_id == user_id:
        return {"error": OWNER_UNENROLL_ERROR, "status": "invalid_operation"}

    enrollment = db.execute(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.course_id == course_id,
            StudentCourseEnrollment.status == "active",
        )
    ).scalar_one_or_none()
    if enrollment is None:
        return {"status": "not_enrolled"}
    enrollment.status = "left"
    db.commit()
    return {"status": "ok"}


def list_my_courses(db: Session, user_id: int) -> list[dict]:
    """我的课程 = owner 的课程 + active 选课的课程（归档课程不出现）。"""
    enrolled_course_ids = select(StudentCourseEnrollment.course_id).where(
        StudentCourseEnrollment.user_id == user_id,
        StudentCourseEnrollment.status == "active",
    )
    courses = db.execute(
        select(Course)
        .where(
            Course.status != "archived",
            or_(Course.owner_user_id == user_id, Course.id.in_(enrolled_course_ids)),
        )
        .order_by(Course.updated_at.desc(), Course.id.desc())
    ).scalars().all()
    return serialize_courses(db, user_id, courses)


def list_discover_courses(
    db: Session,
    user_id: int,
    query: str = "",
    sort: str = "learners",
    page: int = 1,
    page_size: int = 12,
) -> dict:
    """发现页：仅 public + published，支持名称/简介搜索、learners/updated 排序与分页。"""
    page = max(1, page)
    page_size = max(1, min(50, page_size))

    statement = select(Course).where(
        Course.visibility == "public",
        Course.status == "published",
    )
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(Course.name.ilike(pattern), Course.description.ilike(pattern))
        )

    total = db.execute(select(func.count()).select_from(statement.subquery())).scalar_one()

    if sort == "updated":
        statement = statement.order_by(Course.updated_at.desc(), Course.id.desc())
    else:
        learner_counts = (
            select(
                StudentCourseEnrollment.course_id,
                func.count().label("learner_count"),
            )
            .where(
                StudentCourseEnrollment.status == "active",
                StudentCourseEnrollment.role == "learner",
            )
            .group_by(StudentCourseEnrollment.course_id)
            .subquery()
        )
        statement = statement.outerjoin(
            learner_counts,
            learner_counts.c.course_id == Course.id,
        ).order_by(
            func.coalesce(learner_counts.c.learner_count, 0).desc(),
            Course.id.desc(),
        )

    courses = db.execute(
        statement.offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {
        "items": serialize_courses(db, user_id, courses),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_course_detail(db: Session, user_id: int, course_id: int) -> dict | None:
    """课程详情：无读取权限返回 None（API 转 404），有权限时刷新最近访问时间。"""
    course = get_accessible_course(db, user_id, course_id)
    if course is None:
        return None
    touch_course_access(db, user_id, course_id)
    return serialize_courses(db, user_id, [course])[0]


def touch_course_access(db: Session, user_id: int, course_id: int) -> None:
    """更新 active 选课的最近访问时间，无 active 选课不生效。"""
    db.execute(
        update(StudentCourseEnrollment)
        .where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.course_id == course_id,
            StudentCourseEnrollment.status == "active",
        )
        .values(last_accessed_at=func.now())
    )
    db.commit()


def update_course(
    db: Session,
    user_id: int,
    course_id: int,
    name: str | None = None,
    description: str | None = None,
) -> dict:
    """更新课程名称/简介：仅创建者或管理员（无权视为不存在），None 表示不修改。"""
    course = get_accessible_course(db, user_id, course_id, write=True)
    if course is None:
        return {"error": WRITE_ERROR_NOT_FOUND, "status": "not_found"}

    if name is not None:
        trimmed = name.strip()
        if not trimmed:
            return {"error": "课程名称不能为空", "status": "invalid_operation"}
        course.name = trimmed
    if description is not None:
        course.description = description
    db.commit()
    return {"status": "ok", "course": serialize_courses(db, user_id, [course])[0]}


def get_course_readiness(db: Session, course_id: int) -> dict:
    """发布就绪校验：KB 存在 + 至少一条 completed 教材 + 知识图谱节点非空。

    图查询异常时节点数按 0 处理，视为缺失 knowledge_graph。
    """
    has_knowledge_base = (
        db.execute(
            select(CourseKnowledgeBase.id).where(CourseKnowledgeBase.course_id == course_id).limit(1)
        ).first()
        is not None
    )
    processed_material_count = db.execute(
        select(func.count())
        .select_from(CourseMaterial)
        .where(CourseMaterial.course_id == course_id, CourseMaterial.status == "completed")
    ).scalar_one()

    graph_node_count = 0
    try:
        graph_node_count = len(get_graph_data(course_id).get("nodes", []))
    except Exception:
        graph_node_count = 0

    missing: list[str] = []
    if not has_knowledge_base:
        missing.append("knowledge_base")
    if processed_material_count == 0:
        missing.append("processed_material")
    if graph_node_count == 0:
        missing.append("knowledge_graph")

    return {
        "has_knowledge_base": has_knowledge_base,
        "processed_material_count": processed_material_count,
        "graph_node_count": graph_node_count,
        "ready": not missing,
        "missing": missing,
    }


def publish_course(db: Session, user_id: int, course_id: int) -> dict:
    """发布课程：仅创建者/管理员；内容未就绪返回 not_ready，成功置 public + published。"""
    course = get_accessible_course(db, user_id, course_id, write=True)
    if course is None:
        return {"error": WRITE_ERROR_NOT_FOUND, "status": "not_found"}
    if course.status == "archived":
        return {"error": PUBLISH_ARCHIVED_ERROR, "status": "invalid_operation"}

    readiness = get_course_readiness(db, course_id)
    if not readiness["ready"]:
        return {
            "error": PUBLISH_NOT_READY_ERROR,
            "status": "not_ready",
            "missing": readiness["missing"],
        }

    course.visibility = "public"
    course.status = "published"
    course.previous_visibility = None
    course.previous_status = None
    db.commit()
    return {"status": "ok", "course": serialize_courses(db, user_id, [course])[0]}


def unpublish_course(db: Session, user_id: int, course_id: int) -> dict:
    """撤回课程：置 private + draft，已选学生保留选课记录与读取/学习能力。"""
    course = get_accessible_course(db, user_id, course_id, write=True)
    if course is None:
        return {"error": WRITE_ERROR_NOT_FOUND, "status": "not_found"}

    course.visibility = "private"
    course.status = "draft"
    db.commit()
    return {"status": "ok", "course": serialize_courses(db, user_id, [course])[0]}


def archive_course(db: Session, user_id: int, course_id: int) -> dict:
    """归档课程：保存归档前的 (visibility, status) 后置 private + archived。

    归档课程不出现在普通我的课程/发现页，但已选学生仍可读取学习。
    """
    course = get_accessible_course(db, user_id, course_id, write=True)
    if course is None:
        return {"error": WRITE_ERROR_NOT_FOUND, "status": "not_found"}
    if course.status == "archived":
        return {"status": "already_archived", "course": serialize_courses(db, user_id, [course])[0]}

    course.previous_visibility = course.visibility
    course.previous_status = course.status
    course.visibility = "private"
    course.status = "archived"
    db.commit()
    return {"status": "ok", "course": serialize_courses(db, user_id, [course])[0]}


def restore_course(db: Session, user_id: int, course_id: int) -> dict:
    """恢复归档课程：读回归档前的可见性/状态并清空备份字段，可重复执行。"""
    course = get_accessible_course(db, user_id, course_id, write=True)
    if course is None:
        return {"error": WRITE_ERROR_NOT_FOUND, "status": "not_found"}
    if course.status != "archived":
        return {"status": "not_archived", "course": serialize_courses(db, user_id, [course])[0]}

    course.visibility = course.previous_visibility or "public"
    course.status = course.previous_status or "published"
    course.previous_visibility = None
    course.previous_status = None
    db.commit()
    return {"status": "ok", "course": serialize_courses(db, user_id, [course])[0]}


def list_archived_courses(db: Session, user_id: int) -> list[dict]:
    """归档列表：创建者看自己的归档课程，管理员看全部归档课程。"""
    statement = select(Course).where(Course.status == "archived")
    viewer = db.get(User, user_id)
    if viewer is None or not is_admin(viewer):
        statement = statement.where(Course.owner_user_id == user_id)
    statement = statement.order_by(Course.updated_at.desc(), Course.id.desc())
    return serialize_courses(db, user_id, db.execute(statement).scalars().all())


def serialize_courses(db: Session, user_id: int, courses: list[Course]) -> list[dict]:
    """批量组装课程字典（owner 名 / 选课与学习者计数 / 当前用户进度）。"""
    if not courses:
        return []

    viewer = db.get(User, user_id)
    viewer_is_admin = is_admin(viewer)
    course_ids = [course.id for course in courses]

    owner_ids = {course.owner_user_id for course in courses if course.owner_user_id is not None}
    owner_name_map: dict[int, str] = {}
    if owner_ids:
        owner_name_map = {
            user.id: (user.nickname or user.username)
            for user in db.execute(select(User).where(User.id.in_(owner_ids))).scalars()
        }

    learner_count_map = dict(
        db.execute(
            select(StudentCourseEnrollment.course_id, func.count())
            .where(
                StudentCourseEnrollment.course_id.in_(course_ids),
                StudentCourseEnrollment.status == "active",
                StudentCourseEnrollment.role == "learner",
            )
            .group_by(StudentCourseEnrollment.course_id)
        ).all()
    )

    enrolled_course_ids = set(
        db.execute(
            select(StudentCourseEnrollment.course_id).where(
                StudentCourseEnrollment.course_id.in_(course_ids),
                StudentCourseEnrollment.user_id == user_id,
                StudentCourseEnrollment.status == "active",
            )
        ).scalars()
    )

    progress_map = {
        progress.course_id: progress
        for progress in db.execute(
            select(StudentCourseProgress).where(
                StudentCourseProgress.course_id.in_(course_ids),
                StudentCourseProgress.user_id == user_id,
            )
        ).scalars()
    }

    return [
        {
            "id": course.id,
            "name": course.name,
            "description": course.description,
            "owner_user_id": course.owner_user_id,
            "owner_name": owner_name_map.get(course.owner_user_id)
            if course.owner_user_id is not None
            else None,
            "visibility": course.visibility,
            "status": course.status,
            "is_owner": course.owner_user_id == user_id,
            "is_enrolled": course.id in enrolled_course_ids,
            "can_manage": viewer_is_admin or course.owner_user_id == user_id,
            "learner_count": learner_count_map.get(course.id, 0),
            "created_at": course.created_at.isoformat() if course.created_at else None,
            "updated_at": course.updated_at.isoformat() if course.updated_at else None,
            "progress_percent": _progress_percent(progress_map.get(course.id)),
        }
        for course in courses
    ]


def _progress_percent(progress: StudentCourseProgress | None) -> int:
    """学习进度百分比：无进度记录或总节点数为 0 时为 0。"""
    if progress is None or not progress.total_nodes_count:
        return 0
    percent = round(progress.completed_nodes_count / progress.total_nodes_count * 100)
    return max(0, min(100, percent))
