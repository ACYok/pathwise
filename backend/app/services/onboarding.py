"""首次登录引导状态聚合：画像完成度、选课与发现页计数、下一步引导动作。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.course_enrollment import StudentCourseEnrollment
from app.models.student_profile import Course, StudentProfile

ACTION_COMPLETE_PROFILE = "complete_profile"
ACTION_GO_DASHBOARD = "go_dashboard"
ACTION_BROWSE_COURSES = "browse_courses"
ACTION_CREATE_COURSE = "create_course"


def get_onboarding_status(db: Session, user_id: int) -> dict:
    """聚合首次登录引导状态。

    - profile_complete：画像 status == completed（无画像为 False）
    - enrolled_course_count：active 选课数
    - discover_course_count：public + published 课程数
    - active_course_id：last_accessed_at 最近的 active 选课；
      都没有 last_accessed_at 时取 enrolled_at 最近；无选课为 None
    - next_action：画像未完成 > 有选课 > 发现页有课 > 创建课程
    """
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    profile_complete = profile is not None and profile.status == "completed"

    enrollments = db.execute(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.status == "active",
        )
    ).scalars().all()

    discover_course_count = db.execute(
        select(func.count()).select_from(Course).where(
            Course.visibility == "public",
            Course.status == "published",
        )
    ).scalar_one()

    active_course_id = _pick_active_course_id(enrollments)

    if not profile_complete:
        next_action = ACTION_COMPLETE_PROFILE
    elif enrollments:
        next_action = ACTION_GO_DASHBOARD
    elif discover_course_count > 0:
        next_action = ACTION_BROWSE_COURSES
    else:
        next_action = ACTION_CREATE_COURSE

    return {
        "profile_complete": profile_complete,
        "enrolled_course_count": len(enrollments),
        "discover_course_count": discover_course_count,
        "active_course_id": active_course_id,
        "next_action": next_action,
    }


def _pick_active_course_id(enrollments: list[StudentCourseEnrollment]) -> int | None:
    """选最近访问的 active 选课；全部无访问记录时回退到最近选课时间。"""
    if not enrollments:
        return None
    accessed = [item for item in enrollments if item.last_accessed_at is not None]
    if accessed:
        return max(accessed, key=lambda item: item.last_accessed_at).course_id
    return max(enrollments, key=lambda item: item.enrolled_at).course_id
