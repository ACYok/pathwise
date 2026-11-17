"""学习类接口课程访问校验测试。

覆盖：
- 非选课用户不能为私有课程规划路径（404，brief 用例 1）；
- 已选课学生可读自己的控制台数据（brief 用例 2）；
- 仅凭 path_id / branch_id / resource_id 访问无课程访问权的对象被 404；
- 非选课用户读私有课程控制台被 404；
- 已选课学生读自己课程内的路径详情正常放行（正向回归）。
"""

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api import assessment as assessment_api
from app.api import dashboard as dashboard_api
from app.api import path_planner as path_api
from app.api import resource as resource_api
from app.api import tutor as tutor_api
from app.core.database import Base
from app.models import (
    assessment,  # noqa: F401 注册建表
    mastery,  # noqa: F401 注册建表
)
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.course_material import CourseKnowledgeBase, CourseMaterial  # noqa: F401 注册建表
from app.models.knowledge_point import CourseKnowledgePoint  # noqa: F401 注册建表
from app.models.learning_path import (  # noqa: F401 注册建表
    LearningPath,
    LearningPathBranch,
    LearningPathNode,
    StudentCourseProgress,
)
from app.models.resource import ResourceItem, ResourceTask  # noqa: F401 注册建表
from app.models.student_profile import Course, StudentProfile
from app.models.study_session import DailyLearningGoal, StudySession  # noqa: F401 注册建表
from app.models.user import User
from app.schemas.assessment import BranchEvaluationRequest, NodeEvaluationRequest
from app.schemas.path_planner import GoalCompletionDecisionRequest, PlanPathRequest
from app.schemas.resource import GenerateResourceRequest, ResourceLearningEventRequest
from app.schemas.tutor import TutorChatRequest

CRED = HTTPAuthorizationCredentials(scheme="Bearer", credentials="test-token")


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
    }
    db.add_all(users.values())
    db.commit()
    return users


def auth_as(monkeypatch, user: User) -> None:
    monkeypatch.setattr("app.services.auth.get_current_user", lambda token, db: user)


def make_private_course(db: Session, owner_id: int) -> Course:
    course = Course(name="私有机器学习课", owner_user_id=owner_id, visibility="private", status="draft")
    db.add(course)
    db.commit()
    return course


def make_public_course(db: Session, owner_id: int) -> Course:
    """公开已发布课程：任何登录用户可读，但学习写操作必须先选课。"""
    course = Course(name="公开机器学习课", owner_user_id=owner_id, visibility="public", status="published")
    db.add(course)
    db.commit()
    return course


def enroll(db: Session, user: User, course: Course, role: str = "learner") -> StudentCourseEnrollment:
    enrollment = StudentCourseEnrollment(user_id=user.id, course_id=course.id, role=role, status="active")
    db.add(enrollment)
    db.commit()
    return enrollment


def make_path_with_node(db: Session, user_id: int, course_id: int) -> tuple[LearningPath, LearningPathNode]:
    path = LearningPath(user_id=user_id, course_id=course_id, status="active")
    db.add(path)
    db.commit()
    node = LearningPathNode(path_id=path.id, knowledge_node_id="n1", order_index=1, status="active")
    db.add(node)
    db.commit()
    return path, node


# ---- brief 用例 1：非选课用户不能为私有课程规划路径 ----


def test_non_enrolled_user_cannot_generate_path_for_private_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_private_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        path_api.plan_path(req=PlanPathRequest(course_id=course.id), cred=CRED, db=db)
    assert exc_info.value.status_code == 404
    # 未生成任何路径
    assert db.query(LearningPath).all() == []


# ---- brief 用例 2：已选课学生可读自己的控制台数据 ----


def test_enrolled_learner_can_read_dashboard_stats_only_for_self(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = Course(
        name="公开机器学习课",
        owner_user_id=actors["owner"].id,
        visibility="public",
        status="published",
    )
    db.add(course)
    db.commit()
    enroll(db, actors["learner"], course)
    db.add(StudentProfile(user_id=actors["learner"].id, status="completed"))
    db.commit()

    auth_as(monkeypatch, actors["learner"])
    resp = dashboard_api.get_dashboard(course_id=course.id, cred=CRED, db=db)
    assert resp.code == 0
    assert resp.data["onboarding"]["profile_complete"] is True


def test_non_enrolled_user_cannot_read_private_course_dashboard(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_private_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        dashboard_api.get_dashboard(course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


# ---- path_id 反查：自己拥有但已无课程访问权的路径被拒绝 ----


def test_path_detail_of_inaccessible_course_is_denied(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_private_course(db, actors["owner"].id)
    # 遗留数据：other 拥有路径但未选课（归属校验通过，课程访问校验必须拦截）
    path, _ = make_path_with_node(db, actors["other"].id, course.id)

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        path_api.get_path_detail(path_id=path.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


def test_enrolled_learner_can_read_own_path_detail(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_private_course(db, actors["owner"].id)
    enroll(db, actors["learner"], course)
    path, _ = make_path_with_node(db, actors["learner"].id, course.id)

    auth_as(monkeypatch, actors["learner"])
    resp = path_api.get_path_detail(path_id=path.id, cred=CRED, db=db)
    assert resp.code == 0
    assert resp.data["id"] == path.id


# ---- branch_id 反查：无课程访问权时禁止生成补强内容 ----


def test_branch_content_of_inaccessible_course_is_denied(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_private_course(db, actors["owner"].id)
    _, node = make_path_with_node(db, actors["other"].id, course.id)
    branch = LearningPathBranch(node_id=node.id, status="pending")
    db.add(branch)
    db.commit()

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        path_api.generate_branch_content(branch_id=branch.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


# ---- resource_id 反查：无课程访问权的资源详情被拒绝 ----


def test_resource_item_of_inaccessible_course_is_denied(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_private_course(db, actors["owner"].id)
    # 遗留数据：other 名下资源，但课程访问权已失效（归属校验通过，课程访问校验必须拦截）
    item = ResourceItem(
        user_id=actors["other"].id,
        knowledge_node_id="n1",
        course_id=course.id,
        resource_type="doc",
        title="讲义",
        status="published",
    )
    db.add(item)
    db.commit()

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        resource_api.get_resource_item(resource_id=item.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


# ---- 多智能体编排：course_id 在请求体中，同样需要课程访问校验 ----


def test_orchestration_requires_course_access(
    db: Session, actors: dict[str, User], monkeypatch
):
    import asyncio

    from app.api import agents as agents_api
    from app.api.agents import AgentOrchestrationRequest

    course = make_private_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])
    req = AgentOrchestrationRequest(course_id=course.id, task_type="build_knowledge_graph")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(agents_api.start_orchestration(req=req, cred=CRED, db=db))
    assert exc_info.value.status_code == 404


# ---- 学习写门槛：公开已发布课程可读，但未选课不能进行学习写操作 ----


def test_non_enrolled_user_cannot_plan_path_for_public_published_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])

    with pytest.raises(HTTPException) as exc_info:
        path_api.plan_path(req=PlanPathRequest(course_id=course.id), cred=CRED, db=db)

    assert exc_info.value.status_code == 404
    assert db.query(LearningPath).all() == []


def test_enrolled_learner_can_plan_path_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    enroll(db, actors["learner"], course)
    monkeypatch.setattr(
        "app.services.path_planner.plan_path",
        lambda db, user_id, course_id, goal_id: {"id": 1, "course_id": course_id, "nodes": []},
    )

    auth_as(monkeypatch, actors["learner"])
    resp = path_api.plan_path(req=PlanPathRequest(course_id=course.id), cred=CRED, db=db)
    assert resp.code == 0


def test_non_enrolled_user_cannot_adjust_path_or_decide_goal(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    path, _ = make_path_with_node(db, actors["other"].id, course.id)
    auth_as(monkeypatch, actors["other"])

    with pytest.raises(HTTPException) as exc_info:
        path_api.adjust_path(path_id=path.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404

    with pytest.raises(HTTPException) as exc_info:
        path_api.set_goal_completion_decision(
            path_id=path.id,
            req=GoalCompletionDecisionRequest(decision="continue_to_full"),
            cred=CRED,
            db=db,
        )
    assert exc_info.value.status_code == 404


def test_non_enrolled_user_cannot_generate_branch_content_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    _, node = make_path_with_node(db, actors["other"].id, course.id)
    branch = LearningPathBranch(node_id=node.id, status="pending")
    db.add(branch)
    db.commit()

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        path_api.generate_branch_content(branch_id=branch.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


def test_non_enrolled_user_cannot_generate_resources_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])

    with pytest.raises(HTTPException) as exc_info:
        resource_api.generate_resources(
            req=GenerateResourceRequest(knowledge_node_id="n1", course_id=course.id),
            cred=CRED,
            db=db,
        )
    assert exc_info.value.status_code == 404


def test_non_enrolled_user_cannot_record_resource_event_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    item = ResourceItem(
        user_id=actors["other"].id,
        knowledge_node_id="n1",
        course_id=course.id,
        resource_type="doc",
        title="讲义",
        status="published",
    )
    db.add(item)
    db.commit()

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        resource_api.record_resource_event(
            resource_id=item.id,
            body=ResourceLearningEventRequest(event_type="viewed"),
            cred=CRED,
            db=db,
        )
    assert exc_info.value.status_code == 404


def test_non_enrolled_user_cannot_evaluate_node_branch_or_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    _, node = make_path_with_node(db, actors["other"].id, course.id)
    branch = LearningPathBranch(node_id=node.id, status="pending")
    db.add(branch)
    db.commit()

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        assessment_api.evaluate_node(req=NodeEvaluationRequest(node_id=node.id), cred=CRED, db=db)
    assert exc_info.value.status_code == 404

    with pytest.raises(HTTPException) as exc_info:
        assessment_api.evaluate_branch(
            req=BranchEvaluationRequest(branch_id=branch.id), cred=CRED, db=db
        )
    assert exc_info.value.status_code == 404

    with pytest.raises(HTTPException) as exc_info:
        assessment_api.assess_course(course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


def test_enrolled_learner_can_evaluate_node(db: Session, actors: dict[str, User], monkeypatch):
    course = make_public_course(db, actors["owner"].id)
    enroll(db, actors["learner"], course)
    _, node = make_path_with_node(db, actors["learner"].id, course.id)
    monkeypatch.setattr(
        "app.services.assessment.evaluate_node_with_llm",
        lambda db, user_id, node_id, quiz, duration, code: {"node_id": node_id, "passed": True},
    )

    auth_as(monkeypatch, actors["learner"])
    resp = assessment_api.evaluate_node(req=NodeEvaluationRequest(node_id=node.id), cred=CRED, db=db)
    assert resp["code"] == 0
    assert resp["data"]["passed"] is True


def test_non_enrolled_user_cannot_use_tutor_stream_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            tutor_api.tutor_stream(req=TutorChatRequest(message="你好", course_id=course.id), cred=CRED, db=db)
        )
    assert exc_info.value.status_code == 404


def test_non_enrolled_user_can_clear_own_conversations_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    course = make_public_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])

    resp = tutor_api.clear_conversations(course_id=course.id, cred=CRED, db=db)
    assert resp["code"] == 0


def test_non_enrolled_user_cannot_start_orchestration_for_public_course(
    db: Session, actors: dict[str, User], monkeypatch
):
    from app.api import agents as agents_api
    from app.api.agents import AgentOrchestrationRequest

    course = make_public_course(db, actors["owner"].id)
    auth_as(monkeypatch, actors["other"])
    req = AgentOrchestrationRequest(course_id=course.id, task_type="build_knowledge_graph")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(agents_api.start_orchestration(req=req, cred=CRED, db=db))
    assert exc_info.value.status_code == 404

