"""示例社区课程种子脚本测试（scripts/seed_demo_course.py）。

覆盖：
- 未配置 demo 账号密码：返回 missing_password 且不创建任何数据；
- 首次种子成功：创建 demo 用户（role=student）、「机器学习入门」课程（public+published）、
  导入两份示例教材并构建图谱；
- 重复种子幂等：返回 already_exists，不重复导入教材、不重建图谱；
- --force：清理示例课程已有教材与图谱后重建，不影响其他课程；
- CLI 退出码：ok / already_exists 为 0，missing_password 为非 0。

依赖全部注入 fake（纯 ORM 落库），不触发 LLM / Embedding / Milvus / Neo4j。
"""

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
for extra_dir in (ROOT / "backend", ROOT / "scripts"):
    if str(extra_dir) not in sys.path:
        sys.path.insert(0, str(extra_dir))

from app.core.config import settings
from app.core.database import Base
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.course_material import CourseKnowledgeBase, CourseMaterial
from app.models.student_profile import Course
from app.models.user import User
from app.services.demo_course_seed import (
    DEMO_COURSE_NAME,
    _is_missing_password,
    demo_course_seed_enabled,
    seed_demo_course,
)
from seed_demo_course import main

DEMO_PASSWORD = "demo-pass-123"

SEED_FILES = ["01-线性回归.md", "02-梯度下降.md"]


class FakeDependencies:
    """注入 seed_demo_course 的 fake 依赖：纯 ORM 落库，不碰外部服务。"""

    def __init__(self, node_count: int = 4) -> None:
        self.node_count = node_count
        self.saved: list[tuple[int, str, bytes]] = []
        self.processed: list[int] = []
        self.extracted_points: list[tuple[int, int]] = []
        self.graph_builds: list[int] = []
        self.deleted_materials: list[int] = []
        self.deleted_graphs: list[int] = []

    def save_material(self, db: Session, course_id: int, file_name: str, file_content: bytes) -> dict:
        kb = db.execute(
            select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
        ).scalar_one_or_none()
        if kb is None:
            kb = CourseKnowledgeBase(course_id=course_id, name=f"课程知识库{course_id}", status="building")
            db.add(kb)
            db.flush()
        material = CourseMaterial(
            course_id=course_id,
            knowledge_base_id=kb.id,
            file_name=file_name,
            file_path=f"/fake/{file_name}",
            file_type="md",
            file_size=len(file_content),
            status="uploaded",
        )
        db.add(material)
        db.commit()
        db.refresh(material)
        self.saved.append((course_id, file_name, file_content))
        return {"material_id": material.id, "file_name": file_name, "chunk_count": 0, "status": "uploaded"}

    def process_material(self, db: Session, material_id: int) -> None:
        material = db.get(CourseMaterial, material_id)
        assert material is not None
        material.status = "completed"
        kb = db.get(CourseKnowledgeBase, material.knowledge_base_id)
        if kb is not None:
            kb.status = "ready"
        db.commit()
        self.processed.append(material_id)

    def extract_knowledge_points(self, db: Session, material_id: int, course_id: int) -> None:
        self.extracted_points.append((material_id, course_id))

    def extract_and_build_graph(self, db: Session, course_id: int) -> dict:
        self.graph_builds.append(course_id)
        return {"node_count": self.node_count, "edge_count": 2, "status": "completed"}

    def delete_material(self, db: Session, material_id: int) -> None:
        material = db.get(CourseMaterial, material_id)
        if material is not None:
            db.delete(material)
            db.commit()
        self.deleted_materials.append(material_id)

    def delete_graph(self, course_id: int) -> None:
        self.deleted_graphs.append(course_id)


@pytest.fixture
def db() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    yield session
    session.close()


@pytest.fixture(autouse=True)
def demo_settings(monkeypatch):
    """测试统一配置 demo 账号，具体用例可再覆盖。"""
    monkeypatch.setattr(settings, "demo_username", "demo")
    monkeypatch.setattr(settings, "demo_account_password", DEMO_PASSWORD)


def fake_readiness(db: Session, course_id: int) -> dict:
    """发布就绪校验的替身：种子脚本已在内存建图，跳过 Neo4j 读取。"""
    return {"ready": True, "missing": []}


def patch_publish_readiness(monkeypatch) -> None:
    monkeypatch.setattr("app.services.course.get_course_readiness", fake_readiness)


def course_count(db: Session) -> int:
    return len(db.execute(select(Course)).scalars().all())


# ---- 缺密码 ----

def test_seed_requires_demo_password_and_creates_nothing(db: Session, monkeypatch):
    monkeypatch.setattr(settings, "demo_account_password", "")
    deps = FakeDependencies()

    result = seed_demo_course(db, dependencies=deps)

    assert result["status"] == "missing_password"
    assert result["course_id"] is None
    assert result["user_id"] is None
    assert result["materials"] == []
    assert db.execute(select(User)).scalars().all() == []
    assert course_count(db) == 0
    assert db.execute(select(StudentCourseEnrollment)).scalars().all() == []
    assert db.execute(select(CourseMaterial)).scalars().all() == []
    assert deps.saved == []


@pytest.mark.parametrize("value", [None, "", "   ", "CHANGE_ME", "changeme", "ChangeMe", " CHANGE_ME "])
def test_is_missing_password_rejects_empty_and_change_me_placeholder(value: str | None):
    assert _is_missing_password(value) is True


def test_is_missing_password_accepts_real_password():
    assert _is_missing_password(DEMO_PASSWORD) is False


def test_demo_course_seed_enabled_reflects_password(monkeypatch):
    monkeypatch.setattr(settings, "demo_account_password", "")
    assert demo_course_seed_enabled() is False
    monkeypatch.setattr(settings, "demo_account_password", "CHANGE_ME")
    assert demo_course_seed_enabled() is False
    monkeypatch.setattr(settings, "demo_account_password", DEMO_PASSWORD)
    assert demo_course_seed_enabled() is True


@pytest.mark.parametrize("placeholder", ["CHANGE_ME", "changeme", "ChangeMe"])
def test_seed_rejects_change_me_placeholder_and_creates_nothing(
    db: Session, monkeypatch, placeholder: str
):
    """占位密码 CHANGE_ME（大小写不敏感）必须被视为未配置，防止创建公开可猜密码的 demo 账号。"""
    monkeypatch.setattr(settings, "demo_account_password", placeholder)
    deps = FakeDependencies()

    result = seed_demo_course(db, dependencies=deps)

    assert result["status"] == "missing_password"
    assert result["course_id"] is None
    assert result["user_id"] is None
    assert result["materials"] == []
    assert db.execute(select(User)).scalars().all() == []
    assert course_count(db) == 0
    assert db.execute(select(StudentCourseEnrollment)).scalars().all() == []
    assert deps.saved == []


def test_cli_rejects_change_me_placeholder(db: Session, monkeypatch):
    monkeypatch.setattr("app.core.database.SessionLocal", lambda: db)
    monkeypatch.setattr("app.services.demo_course_seed.SeedDependencies", FakeDependencies)
    monkeypatch.setattr(settings, "demo_account_password", "CHANGE_ME")
    assert main([]) != 0  # 占位密码 → 失败


# ---- 首次成功 ----

def test_seed_first_run_creates_demo_course(db: Session, monkeypatch):
    patch_publish_readiness(monkeypatch)
    deps = FakeDependencies()

    result = seed_demo_course(db, dependencies=deps)

    assert result["status"] == "ok"
    assert result["graph_node_count"] == deps.node_count
    assert len(deps.extracted_points) == len(deps.processed)

    user = db.execute(select(User).where(User.username == "demo")).scalar_one()
    assert result["user_id"] == user.id
    assert user.role == "student"

    course = db.execute(select(Course)).scalar_one()
    assert result["course_id"] == course.id
    assert course.name == DEMO_COURSE_NAME
    assert course.owner_user_id == user.id
    assert (course.visibility, course.status) == ("public", "published")

    enrollment = db.execute(select(StudentCourseEnrollment)).scalar_one()
    assert (enrollment.user_id, enrollment.role, enrollment.status) == (user.id, "owner", "active")

    assert [name for _, name, _ in deps.saved] == SEED_FILES
    assert deps.processed == [m["material_id"] for m in result["materials"]]
    assert deps.graph_builds == [course.id]

    materials = result["materials"]
    assert len(materials) == 2
    assert all(m["status"] == "completed" for m in materials)


def test_seed_imports_real_markdown_content(db: Session, monkeypatch):
    """示例教材必须为真实教学内容：可解码、含章节标题、体量足够分块。"""
    patch_publish_readiness(monkeypatch)
    deps = FakeDependencies()

    seed_demo_course(db, dependencies=deps)

    assert len(deps.saved) == 2
    for _, _file_name, content in deps.saved:
        text = content.decode("utf-8")
        assert "# " in text  # 一级章节标题（供章节树提取）
        assert len(text) > 1500  # 足够分块与图谱提取


# ---- 幂等 ----

def test_seed_is_idempotent(db: Session, monkeypatch):
    patch_publish_readiness(monkeypatch)
    first = seed_demo_course(db, dependencies=FakeDependencies())
    deps = FakeDependencies()

    second = seed_demo_course(db, dependencies=deps)

    assert first["status"] == "ok"
    assert second["status"] == "already_exists"
    assert second["course_id"] == first["course_id"]
    assert second["user_id"] == first["user_id"]
    assert len(db.execute(select(User)).scalars().all()) == 1
    assert course_count(db) == 1
    assert len(db.execute(select(CourseMaterial)).scalars().all()) == 2
    # 不重复导入、不重建图谱
    assert deps.saved == []
    assert deps.processed == []
    assert deps.graph_builds == []
    # 课程保持公开已发布，不被回退
    course = db.get(Course, second["course_id"])
    assert (course.visibility, course.status) == ("public", "published")


# ---- force 重建 ----

def test_force_rebuilds_only_demo_course(db: Session, monkeypatch):
    patch_publish_readiness(monkeypatch)
    first = seed_demo_course(db, dependencies=FakeDependencies())
    course_id = first["course_id"]
    old_material_ids = sorted(m["material_id"] for m in first["materials"])

    other = Course(
        name="其他课程",
        owner_user_id=first["user_id"],
        visibility="public",
        status="published",
    )
    db.add(other)
    db.commit()
    other_kb = CourseKnowledgeBase(course_id=other.id, name="其他课程知识库", status="ready")
    db.add(other_kb)
    db.commit()

    deps = FakeDependencies(node_count=6)
    rebuilt = seed_demo_course(db, force=True, dependencies=deps)

    assert rebuilt["status"] == "ok"
    assert rebuilt["course_id"] == course_id
    assert rebuilt["graph_node_count"] == 6
    assert course_count(db) == 2
    # 旧教材删除、图谱删除、重新导入两份教材
    assert deps.deleted_materials == old_material_ids
    assert deps.deleted_graphs == [course_id]
    assert [name for _, name, _ in deps.saved] == SEED_FILES
    new_material_ids = sorted(m["material_id"] for m in rebuilt["materials"])
    assert len(new_material_ids) == 2
    current = db.execute(select(CourseMaterial).where(CourseMaterial.course_id == course_id)).scalars().all()
    assert len(current) == 2
    assert all(m.status == "completed" for m in current)
    # 课程重新发布
    course = db.get(Course, course_id)
    assert (course.visibility, course.status) == ("public", "published")
    # 其他课程的知识库不受影响
    assert db.get(CourseKnowledgeBase, other_kb.id) is not None


# ---- CLI 退出码 ----

def test_cli_exit_codes(db: Session, monkeypatch):
    monkeypatch.setattr("app.core.database.SessionLocal", lambda: db)
    monkeypatch.setattr("app.services.demo_course_seed.SeedDependencies", FakeDependencies)

    monkeypatch.setattr(settings, "demo_account_password", "")
    assert main([]) != 0  # 缺密码 → 失败

    monkeypatch.setattr(settings, "demo_account_password", DEMO_PASSWORD)
    patch_publish_readiness(monkeypatch)
    assert main([]) == 0  # 首次成功
    assert main([]) == 0  # 幂等 already_exists
    assert main(["--force"]) == 0  # force 重建成功
