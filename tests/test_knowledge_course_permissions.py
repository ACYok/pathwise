"""知识库与图谱权限收口测试。

覆盖：
- 非课程成员上传教材被拒（404），选课学生可读不可写；
- save_material 不再自动建课（课程不存在抛 ValueError）；
- course_id=0（未指定课程）时列表/检索返回空结果，不再返回全局数据；
- 图谱构建/删除需要写权限，图谱/节点读取需要读权限。
"""

import io
import json
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.base import AgentOutput
from app.agents.messages import AgentStatus
from app.api import knowledge as knowledge_api
from app.api import knowledge_graph as knowledge_graph_api
from app.core.database import Base
from app.models import mastery  # noqa: F401 注册建表
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.course_material import CourseKnowledgeBase, CourseMaterial
from app.models.knowledge_point import CourseKnowledgePoint
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode  # noqa: F401 注册建表
from app.models.resource import ResourceItem, ResourceTask  # noqa: F401 注册建表
from app.models.student_profile import Course, StudentProfile  # noqa: F401 注册建表
from app.models.user import User
from app.schemas.knowledge_graph import BuildGraphRequest
from app.services import assessment as assessment_service
from app.services import knowledge as knowledge_service
from app.services import knowledge_graph as kg_service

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


@pytest.fixture
def course(db: Session, actors: dict[str, User]) -> Course:
    course = Course(name="机器学习", owner_user_id=actors["owner"].id, visibility="private", status="draft")
    db.add(course)
    db.commit()
    return course


@pytest.fixture
def learner_enrollment(
    db: Session, actors: dict[str, User], course: Course
) -> StudentCourseEnrollment:
    enrollment = StudentCourseEnrollment(
        user_id=actors["learner"].id, course_id=course.id, role="learner", status="active"
    )
    db.add(enrollment)
    db.commit()
    return enrollment


def auth_as(monkeypatch, user: User) -> None:
    monkeypatch.setattr("app.services.auth.get_current_user", lambda token, db: user)


def make_upload_file(name: str = "讲义.md", content: bytes = b"# demo") -> UploadFile:
    return UploadFile(filename=name, file=io.BytesIO(content))


def make_material(db: Session, course_id: int, tmp_path: Path) -> CourseMaterial:
    file_path = tmp_path / f"material_{course_id}.md"
    file_path.write_bytes(b"# demo")
    kb = CourseKnowledgeBase(course_id=course_id, name="知识库", status="ready")
    db.add(kb)
    db.flush()
    material = CourseMaterial(
        course_id=course_id,
        knowledge_base_id=kb.id,
        file_name=file_path.name,
        file_path=str(file_path),
        file_type="md",
        file_size=6,
        status="completed",
    )
    db.add(material)
    db.commit()
    return material


# ---- 上传/删除教材权限 ----


def test_other_user_cannot_upload_material_to_private_course(
    db: Session, actors: dict[str, User], course: Course, monkeypatch, tmp_path: Path
):
    monkeypatch.setattr(knowledge_service, "MATERIALS_DIR", str(tmp_path))
    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.upload_material(file=make_upload_file(), course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404
    # 未写入任何材料
    assert db.execute(select(CourseMaterial)).scalars().all() == []


def test_learner_cannot_upload_material(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(knowledge_service, "MATERIALS_DIR", str(tmp_path))
    auth_as(monkeypatch, actors["learner"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.upload_material(file=make_upload_file(), course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


def test_owner_can_upload_material(
    db: Session, actors: dict[str, User], course: Course, monkeypatch, tmp_path: Path
):
    monkeypatch.setattr(knowledge_service, "MATERIALS_DIR", str(tmp_path))
    monkeypatch.setattr(knowledge_api, "_process_background", lambda material_id: None)
    auth_as(monkeypatch, actors["owner"])
    resp = knowledge_api.upload_material(file=make_upload_file(), course_id=course.id, cred=CRED, db=db)
    assert resp.code == 0
    material = db.get(CourseMaterial, resp.data["material_id"])
    assert material is not None
    assert material.course_id == course.id


def test_enrolled_learner_can_read_but_not_delete_materials(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
    tmp_path: Path,
):
    material = make_material(db, course.id, tmp_path)

    auth_as(monkeypatch, actors["learner"])
    resp = knowledge_api.list_materials(course_id=course.id, cred=CRED, db=db)
    assert resp.code == 0
    assert [m["id"] for m in resp.data] == [material.id]

    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.delete_material(material_id=material.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404
    assert db.get(CourseMaterial, material.id) is not None


def test_owner_can_delete_material(
    db: Session, actors: dict[str, User], course: Course, monkeypatch, tmp_path: Path
):
    material = make_material(db, course.id, tmp_path)
    assert Path(material.file_path).exists()

    class DummyMilvusClient:
        def has_collection(self, name: str) -> bool:
            return False

        def delete(self, *args, **kwargs):
            pass

    monkeypatch.setattr("app.core.milvus.get_client", lambda: DummyMilvusClient())
    auth_as(monkeypatch, actors["owner"])
    resp = knowledge_api.delete_material(material_id=material.id, cred=CRED, db=db)
    assert resp.data == {"status": "ok"}
    assert db.get(CourseMaterial, material.id) is None
    assert not Path(material.file_path).exists()


def test_delete_missing_material_returns_404(
    db: Session, actors: dict[str, User], monkeypatch
):
    auth_as(monkeypatch, actors["owner"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.delete_material(material_id=999999, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


# ---- save_material 不再自动建课 ----


def test_save_material_rejects_missing_course(db: Session, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(knowledge_service, "MATERIALS_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="课程不存在"):
        knowledge_service.save_material(db, 999999, "a.md", b"# demo")
    # 不落库、不落盘、不建知识库
    assert db.execute(select(CourseMaterial)).scalars().all() == []
    assert db.execute(select(CourseKnowledgeBase)).scalars().all() == []
    assert list(tmp_path.iterdir()) == []


def test_save_material_creates_kb_and_material_for_existing_course(
    db: Session, course: Course, monkeypatch, tmp_path: Path
):
    monkeypatch.setattr(knowledge_service, "MATERIALS_DIR", str(tmp_path))
    result = knowledge_service.save_material(db, course.id, "a.md", b"# demo")
    assert result["status"] == "uploaded"
    material = db.get(CourseMaterial, result["material_id"])
    assert material is not None
    assert material.course_id == course.id
    assert material.knowledge_base_id is not None


# ---- course_id=0：未指定课程返回空结果 ----


def test_search_without_course_returns_empty(
    db: Session, actors: dict[str, User], course: Course, monkeypatch, tmp_path: Path
):
    make_material(db, course.id, tmp_path)
    auth_as(monkeypatch, actors["owner"])
    resp = knowledge_api.search(q="demo", course_id=0, cred=CRED, db=db)
    assert resp.code == 0
    assert resp.data == []


def test_list_materials_without_course_returns_empty(
    db: Session, actors: dict[str, User], course: Course, monkeypatch, tmp_path: Path
):
    make_material(db, course.id, tmp_path)
    auth_as(monkeypatch, actors["owner"])
    resp = knowledge_api.list_materials(course_id=0, cred=CRED, db=db)
    assert resp.code == 0
    assert resp.data == []


def test_service_returns_empty_without_course(
    db: Session, course: Course, tmp_path: Path
):
    make_material(db, course.id, tmp_path)
    assert knowledge_service.search_knowledge(db, "demo", course_id=0) == []
    assert knowledge_service.list_materials(db, course_id=0) == []
    assert len(knowledge_service.list_materials(db, course_id=course.id)) == 1


# ---- 列表/检索/知识点读取权限 ----


def test_other_user_cannot_read_course_knowledge(
    db: Session, actors: dict[str, User], course: Course, monkeypatch, tmp_path: Path
):
    make_material(db, course.id, tmp_path)
    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.search(q="demo", course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404
    with pytest.raises(HTTPException):
        knowledge_api.list_materials(course_id=course.id, cred=CRED, db=db)
    with pytest.raises(HTTPException):
        knowledge_api.list_knowledge_points(course_id=course.id, cred=CRED, db=db)


def test_learner_can_read_points_other_cannot(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
    tmp_path: Path,
):
    material = make_material(db, course.id, tmp_path)
    kp = CourseKnowledgePoint(
        course_id=course.id,
        material_id=material.id,
        name="梯度下降",
        category="algorithm",
        summary="最优化算法",
        order_index=0,
    )
    db.add(kp)
    db.commit()

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.get_knowledge_point(point_id=kp.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404

    auth_as(monkeypatch, actors["learner"])
    resp = knowledge_api.get_knowledge_point(point_id=kp.id, cred=CRED, db=db)
    assert resp.code == 0
    assert resp.data["id"] == kp.id


def test_get_missing_knowledge_point_returns_http_404(
    db: Session, actors: dict[str, User], monkeypatch
):
    """知识点不存在与其他接口保持一致：抛 HTTP 404，而不是 200 + code=404。"""
    auth_as(monkeypatch, actors["owner"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.get_knowledge_point(point_id=999999, cred=CRED, db=db)
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "知识点不存在"


def test_extract_knowledge_points_requires_write(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
    tmp_path: Path,
):
    make_material(db, course.id, tmp_path)
    auth_as(monkeypatch, actors["learner"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_api.extract_knowledge_points(course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


# ---- 图谱权限 ----


def test_build_graph_requires_write(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
):
    req = BuildGraphRequest(course_id=course.id)
    auth_as(monkeypatch, actors["learner"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_graph_api.build_graph(req=req, cred=CRED, db=db)
    assert exc_info.value.status_code == 404

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException):
        knowledge_graph_api.build_graph(req=req, cred=CRED, db=db)


def test_delete_graph_requires_write(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
):
    auth_as(monkeypatch, actors["learner"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_graph_api.delete_graph(course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404


def test_owner_can_delete_graph(db: Session, actors: dict[str, User], course: Course, monkeypatch):
    monkeypatch.setattr(kg_service, "delete_graph", lambda course_id: None)
    auth_as(monkeypatch, actors["owner"])
    resp = knowledge_graph_api.delete_graph(course_id=course.id, cred=CRED, db=db)
    assert resp.data == {"status": "deleted"}


def test_get_graph_requires_read_access(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
):
    monkeypatch.setattr(kg_service, "get_graph_data", lambda *args, **kwargs: {"nodes": [], "edges": []})

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_graph_api.get_graph(course_id=course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404

    auth_as(monkeypatch, actors["learner"])
    resp = knowledge_graph_api.get_graph(course_id=course.id, cred=CRED, db=db)
    assert resp.data == {"nodes": [], "edges": []}


def test_get_node_requires_course_access(
    db: Session,
    actors: dict[str, User],
    course: Course,
    learner_enrollment: StudentCourseEnrollment,
    monkeypatch,
):
    monkeypatch.setattr(
        kg_service,
        "get_node_detail",
        lambda node_id: {"id": "n1", "name": "节点", "category": "concept", "course_id": course.id},
    )
    monkeypatch.setattr(kg_service, "get_node_learning_snapshot", lambda db, user_id, node_id: {})

    auth_as(monkeypatch, actors["other"])
    with pytest.raises(HTTPException) as exc_info:
        knowledge_graph_api.get_node(node_id="n1", cred=CRED, db=db)
    assert exc_info.value.status_code == 404

    auth_as(monkeypatch, actors["learner"])
    resp = knowledge_graph_api.get_node(node_id="n1", cred=CRED, db=db)
    assert resp.data["id"] == "n1"


def test_get_node_without_course_id_is_denied(
    db: Session, actors: dict[str, User], monkeypatch
):
    monkeypatch.setattr(
        kg_service,
        "get_node_detail",
        lambda node_id: {"id": "n1", "name": "节点", "category": "concept"},
    )
    auth_as(monkeypatch, actors["owner"])
    with pytest.raises(HTTPException):
        knowledge_graph_api.get_node(node_id="n1", cred=CRED, db=db)


# ---- 回归：评估/补强 RAG 必须透传课程 course_id ----
# search_knowledge 收口后 course_id<=0 恒返回空，评估若仍以默认 0 调用则
# chunk_context 静默为空（模块级 mock 掩盖了该回归），此处用 spy 断言实际传参。


class SearchSpy:
    """记录 search_knowledge 调用参数并返回空结果，用于断言 course_id 透传。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, db, query, course_id: int = 0, top_k: int = 5) -> list:
        self.calls.append({"query": query, "course_id": course_id, "top_k": top_k})
        return []


class FakeNodeEvalAgent:
    async def run(self, agent_input) -> AgentOutput:
        return AgentOutput(
            status=AgentStatus.DONE,
            data={
                "passed": False,
                "score": 55,
                "weak_points": ["概念混淆"],
                "recommendation": "重新学习",
                "understanding_summary": "",
            },
        )


class FakeReinforcementAgent:
    async def run(self, agent_input) -> AgentOutput:
        return AgentOutput(status=AgentStatus.DONE, data={"content": "# 补强材料"})


QUIZ_RESULTS = [{"question": "什么是梯度下降？", "student_answer": "优化算法"}]


def make_path_with_node(db: Session, user_id: int, course_id: int) -> tuple[LearningPath, LearningPathNode]:
    path = LearningPath(user_id=user_id, course_id=course_id, status="active")
    db.add(path)
    db.flush()
    node = LearningPathNode(
        path_id=path.id, knowledge_node_id="node_ml_1", order_index=1, status="active"
    )
    db.add(node)
    db.commit()
    return path, node


def make_published_quiz(db: Session, course_id: int, knowledge_node_id: str, user_id: int) -> None:
    quiz = ResourceItem(
        user_id=user_id,
        knowledge_node_id=knowledge_node_id,
        course_id=course_id,
        resource_type="quiz",
        title="评估题",
        status="published",
        content=json.dumps(
            {"questions": [{"question": "什么是梯度下降？", "answer": "优化算法"}]},
            ensure_ascii=False,
        ),
    )
    db.add(quiz)
    db.commit()


def test_evaluate_node_passes_course_id_to_search(db: Session, monkeypatch):
    user_id = 1
    path, node = make_path_with_node(db, user_id, course_id=7)
    make_published_quiz(db, path.course_id, node.knowledge_node_id, user_id)

    spy = SearchSpy()
    monkeypatch.setattr(assessment_service, "search_knowledge", spy)
    monkeypatch.setattr(assessment_service, "NodeEvaluationAgent", FakeNodeEvalAgent)
    monkeypatch.setattr(assessment_service, "_get_node_name", lambda knowledge_node_id: "梯度下降")

    result = assessment_service.evaluate_node_with_llm(db, user_id, node.id, QUIZ_RESULTS)
    assert result["passed"] is False
    assert len(spy.calls) == 1
    assert spy.calls[0]["course_id"] == path.course_id
    assert spy.calls[0]["course_id"] != 0


def test_evaluate_branch_passes_course_id_to_search(db: Session, monkeypatch):
    user_id = 1
    path, node = make_path_with_node(db, user_id, course_id=7)
    make_published_quiz(db, path.course_id, node.knowledge_node_id, user_id)
    branch = LearningPathBranch(
        node_id=node.id,
        status="pending",
        reason=json.dumps({"weak_points": [], "recommendation": "", "rounds": []}, ensure_ascii=False),
    )
    db.add(branch)
    db.commit()

    spy = SearchSpy()
    monkeypatch.setattr(assessment_service, "search_knowledge", spy)
    monkeypatch.setattr(assessment_service, "NodeEvaluationAgent", FakeNodeEvalAgent)
    monkeypatch.setattr(assessment_service, "_get_node_name", lambda knowledge_node_id: "梯度下降")

    result = assessment_service.evaluate_branch_with_llm(db, user_id, branch.id, QUIZ_RESULTS)
    assert result["passed"] is False
    assert len(spy.calls) == 1
    assert spy.calls[0]["course_id"] == path.course_id
    assert spy.calls[0]["course_id"] != 0


def test_generate_branch_content_passes_course_id_to_search(db: Session, monkeypatch):
    user_id = 1
    path, node = make_path_with_node(db, user_id, course_id=7)
    branch = LearningPathBranch(
        node_id=node.id,
        status="pending",
        reason=json.dumps(
            {
                "weak_points": ["概念混淆"],
                "recommendation": "重新学习",
                "rounds": [
                    {
                        "round": 1,
                        "score": 55,
                        "weak_points": ["概念混淆"],
                        "recommendation": "重新学习",
                    }
                ],
            },
            ensure_ascii=False,
        ),
    )
    db.add(branch)
    db.commit()

    spy = SearchSpy()
    monkeypatch.setattr(assessment_service, "search_knowledge", spy)
    monkeypatch.setattr(assessment_service, "ReinforcementAgent", FakeReinforcementAgent)
    monkeypatch.setattr(assessment_service, "_get_node_name", lambda knowledge_node_id: "梯度下降")

    result = assessment_service.generate_branch_content(db, branch.id, user_id)
    assert result["cached"] is False
    assert result["content"] == "# 补强材料"
    assert len(spy.calls) == 1
    assert spy.calls[0]["course_id"] == path.course_id
    assert spy.calls[0]["course_id"] != 0


def test_build_status_is_scoped_by_course_and_permission(
    db: Session, actors: dict[str, User], course: Course, monkeypatch
):
    other_course = Course(
        name="他人的私有课", owner_user_id=actors["other"].id, visibility="private", status="draft"
    )
    db.add(other_course)
    db.commit()
    knowledge_graph_api._last_build_results = {
        course.id: {"status": "completed", "node_count": 3},
        other_course.id: {"status": "completed", "node_count": 9},
    }
    knowledge_graph_api._last_build_course_id = other_course.id

    auth_as(monkeypatch, actors["owner"])
    own = knowledge_graph_api.get_build_status(course_id=course.id, cred=CRED, db=db)
    assert own.data["node_count"] == 3

    with pytest.raises(HTTPException) as exc_info:
        knowledge_graph_api.get_build_status(course_id=other_course.id, cred=CRED, db=db)
    assert exc_info.value.status_code == 404
