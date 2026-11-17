"""课程权限判定：统一收敛课程读写权限，拒绝一律返回 None，由调用方转为 404。"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.course_enrollment import StudentCourseEnrollment
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.models.student_profile import Course
from app.models.user import User

COURSE_NOT_FOUND_DETAIL = "课程不存在"


def is_admin(user: User | None) -> bool:
    """管理员判定：仅看 role 字段。"""
    return user is not None and user.role == "admin"


def has_active_enrollment(db: Session, user_id: int, course_id: int) -> bool:
    """是否存在 active 状态的选课记录（role 不限 owner / learner）。"""
    statement = (
        select(StudentCourseEnrollment.id)
        .where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.course_id == course_id,
            StudentCourseEnrollment.status == "active",
        )
        .limit(1)
    )
    return db.execute(statement).first() is not None


def get_accessible_course(db: Session, user_id: int, course_id: int, *, write: bool = False) -> Course | None:
    """按权限返回课程，无权限（含课程/用户不存在）统一返回 None。

    读取权限 = 管理员 / 创建者 / active 选课学生 / (public 且 published)。
    写权限 = 管理员 / 创建者。
    """
    course = db.get(Course, course_id)
    if course is None:
        return None
    user = db.get(User, user_id)
    if user is None:
        return None

    if is_admin(user) or course.owner_user_id == user_id:
        return course
    if write:
        return None
    if has_active_enrollment(db, user_id, course_id):
        return course
    if course.visibility == "public" and course.status == "published":
        return course
    return None


def get_branch_course_id(db: Session, branch_id: int) -> int | None:
    """反查补强分支所属课程；分支/节点/路径缺失返回 None（由业务层保持原有错误）。"""
    branch = db.get(LearningPathBranch, branch_id)
    if branch is None:
        return None
    node = db.get(LearningPathNode, branch.node_id)
    if node is None:
        return None
    path = db.get(LearningPath, node.path_id)
    return path.course_id if path is not None else None


def require_course_access(db: Session, user_id: int, course_id: int, *, write: bool = False) -> Course:
    """无权限抛 HTTPException(404)，不暴露课程存在性。"""
    course = get_accessible_course(db, user_id, course_id, write=write)
    if course is None:
        raise HTTPException(status_code=404, detail=COURSE_NOT_FOUND_DETAIL)
    return course


def require_course_learning_access(db: Session, user_id: int, course_id: int) -> Course:
    """学习写操作门槛：在课程读取权限之上，非 owner / admin 必须存在 active 选课。

    适用于路径规划、资源生成、评估提交、辅导等学习写入口 —— public+published 课程
    对任意登录用户可读，但只有选课后才能学习（防止绕过选课门槛白嫖 LLM 生成成本）。
    无权限统一抛 404，不暴露课程存在性。
    """
    course = require_course_access(db, user_id, course_id, write=False)
    user = db.get(User, user_id)
    if is_admin(user) or course.owner_user_id == user_id:
        return course
    if has_active_enrollment(db, user_id, course_id):
        return course
    raise HTTPException(status_code=404, detail=COURSE_NOT_FOUND_DETAIL)
