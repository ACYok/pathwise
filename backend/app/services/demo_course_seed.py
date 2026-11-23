"""示例社区课程种子服务：创建 demo 账号与「机器学习入门」公开课。

供两处调用：
- 应用启动时后台自动生成（main.py lifespan，见 demo_course_seed_enabled）；
- CLI 手动重建（scripts/seed_demo_course.py 的 --force 入口）。

行为：
- 读取 settings.demo_username / settings.demo_account_password，密码为空或为占位值
  CHANGE_ME / changeme（大小写不敏感）直接返回 missing_password，不创建任何数据；
- 创建或复用 demo 用户（role=student，密码取自配置）；创建「机器学习入门」课程
  （private+draft → 导入教材 → 处理 → 构建知识图谱 → 发布为 public+published）；
- 示例课程已存在且未指定 force 时幂等返回 already_exists，不重复导入；
  该短路只检查课程是否存在，若上次运行中途失败（教材未完成/课程仍为 draft），
  需要 force 重建，本服务不会自动检测并修复；
- force 先清理示例课程已有教材与图谱，再重建（只影响示例课程）。

说明：
- 示例教材为 Markdown（backend/app/seed_data/machine-learning/），上传管线
  knowledge.process_material 面向 MinerU/PDF，无法处理纯文本，因此本服务复用
  knowledge 服务的章节提取/分块逻辑直接处理 Markdown 原文，再走同一套
  向量化（Embedding + Milvus）与落库流程；
- 依赖通过 SeedDependencies 注入，测试可传 fake 避免触发 LLM/Embedding/Milvus/Neo4j。
"""

import json
import logging
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.course_enrollment import StudentCourseEnrollment
from app.models.course_material import CourseKnowledgeBase, CourseMaterial
from app.models.student_profile import Course
from app.models.user import User
from app.services import course as course_service
from app.services import knowledge as knowledge_service
from app.services import knowledge_graph as knowledge_graph_service

logger = logging.getLogger(__name__)

DEMO_COURSE_NAME = "机器学习入门"
DEMO_COURSE_DESCRIPTION = (
    "机器学习入门示例课程：线性回归与梯度下降（种子脚本生成，可用 --force 重建）"
)
SEED_DATA_DIR = Path(__file__).resolve().parents[1] / "seed_data" / "machine-learning"


class SeedDependencies:
    """种子服务的外部依赖集合：默认调用真实服务，测试注入 fake 避免触发外部系统。"""

    def save_material(self, db: Session, course_id: int, file_name: str, file_content: bytes) -> dict:
        """保存教材文件并创建材料记录。"""
        return knowledge_service.save_material(db, course_id, file_name, file_content)

    def process_material(self, db: Session, material_id: int) -> None:
        """处理教材：章节提取 → 分块 → 向量化 → 落库。"""
        _process_text_material(db, material_id)

    def extract_knowledge_points(self, db: Session, material_id: int, course_id: int) -> None:
        """从已处理教材提取结构化知识点，保证示例课程知识页有内容。"""
        knowledge_service._extract_knowledge_points(material_id, course_id)

    def extract_and_build_graph(self, db: Session, course_id: int) -> dict:
        """从已处理教材构建知识图谱。"""
        return knowledge_graph_service.extract_and_build_graph(db, course_id)

    def delete_material(self, db: Session, material_id: int) -> None:
        """删除教材及其关联数据（文件 / chunk / 向量 / 知识点）。"""
        knowledge_service.delete_material(db, material_id)

    def delete_graph(self, course_id: int) -> None:
        """删除课程知识图谱。"""
        knowledge_graph_service.delete_graph(course_id)


def _is_missing_password(password: str | None) -> bool:
    """密码缺失判定：空值或占位值 CHANGE_ME / changeme（大小写不敏感）都视为未配置。"""
    normalized = (password or "").strip().lower()
    return not normalized or normalized in ("change_me", "changeme")


def demo_course_seed_enabled() -> bool:
    """启动时是否自动生成示例社区课程：DEMO_ACCOUNT_PASSWORD 已配置真实密码。"""
    return not _is_missing_password(settings.demo_account_password)


def seed_demo_course(
    db: Session,
    *,
    force: bool = False,
    dependencies: SeedDependencies | None = None,
) -> dict:
    """创建/重建示例社区课程「机器学习入门」，幂等可重复执行。

    返回至少包含 status / course_id / user_id / materials / graph_node_count；
    status 取值：ok / already_exists / missing_password / publish_failed。
    """
    deps = dependencies or SeedDependencies()

    if _is_missing_password(settings.demo_account_password):
        return {
            "status": "missing_password",
            "course_id": None,
            "user_id": None,
            "materials": [],
            "graph_node_count": 0,
        }

    user = _ensure_demo_user(db)
    course = _find_demo_course(db, user.id)

    if course is not None and not force:
        _ensure_owner_enrollment(db, user.id, course.id)
        return {
            "status": "already_exists",
            "course_id": course.id,
            "user_id": user.id,
            "materials": _serialize_materials(db, course.id),
            # 未重建，不读图库；图谱节点数只在重建时统计
            "graph_node_count": 0,
        }

    if course is None:
        created = course_service.create_course(db, user.id, DEMO_COURSE_NAME, DEMO_COURSE_DESCRIPTION)
        course = db.get(Course, created["id"])
    else:
        _clear_course_content(db, course.id, deps)

    _import_materials(db, course.id, deps)
    graph_result = deps.extract_and_build_graph(db, course.id)
    node_count = graph_result.get("node_count", 0) if isinstance(graph_result, dict) else 0

    publish_result = course_service.publish_course(db, user.id, course.id)
    if publish_result.get("status") != "ok":
        logger.error("示例课程发布失败: %s", publish_result)
        return {
            "status": "publish_failed",
            "error": publish_result.get("error", ""),
            "missing": publish_result.get("missing", []),
            "course_id": course.id,
            "user_id": user.id,
            "materials": _serialize_materials(db, course.id),
            "graph_node_count": int(node_count or 0),
        }

    return {
        "status": "ok",
        "course_id": course.id,
        "user_id": user.id,
        "materials": _serialize_materials(db, course.id),
        "graph_node_count": int(node_count or 0),
    }


def _ensure_demo_user(db: Session) -> User:
    """创建或复用 demo 用户；已存在则原样复用（不改角色/密码）。"""
    username = settings.demo_username or "demo"
    user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if user is None:
        user = User(
            username=username,
            hashed_password=hash_password(settings.demo_account_password),
            role="student",
            nickname="演示同学",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def _find_demo_course(db: Session, user_id: int) -> Course | None:
    """查找示例课程：按名称且归属 demo 用户（他人同名课程视为无关课程）。"""
    return db.execute(
        select(Course).where(
            Course.name == DEMO_COURSE_NAME,
            Course.owner_user_id == user_id,
        )
    ).scalar_one_or_none()


def _ensure_owner_enrollment(db: Session, user_id: int, course_id: int) -> None:
    """补齐 demo 用户的 owner 选课记录（幂等）。"""
    enrollment = db.execute(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.user_id == user_id,
            StudentCourseEnrollment.course_id == course_id,
        )
    ).scalar_one_or_none()
    if enrollment is None:
        db.add(
            StudentCourseEnrollment(
                user_id=user_id,
                course_id=course_id,
                role="owner",
                status="active",
            )
        )
    else:
        enrollment.role = "owner"
        enrollment.status = "active"
    db.commit()


def _clear_course_content(db: Session, course_id: int, deps: SeedDependencies) -> None:
    """清理示例课程已有教材、图谱与知识库（只影响该课程）。"""
    materials = db.execute(
        select(CourseMaterial)
        .where(CourseMaterial.course_id == course_id)
        .order_by(CourseMaterial.id)
    ).scalars().all()
    for material in materials:
        deps.delete_material(db, material.id)
    deps.delete_graph(course_id)
    db.execute(delete(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id))
    db.commit()


def _import_materials(db: Session, course_id: int, deps: SeedDependencies) -> None:
    """逐份导入 seed_data 中的 Markdown 教材，跳过已处理完成的同名教材。"""
    if not SEED_DATA_DIR.is_dir():
        raise FileNotFoundError(f"示例教材目录不存在: {SEED_DATA_DIR}")
    for md_file in sorted(SEED_DATA_DIR.glob("*.md")):
        existing = db.execute(
            select(CourseMaterial).where(
                CourseMaterial.course_id == course_id,
                CourseMaterial.file_name == md_file.name,
            )
        ).scalars().all()
        if any(material.status == "completed" for material in existing):
            logger.info("教材 %s 已处理，跳过", md_file.name)
            continue
        saved = deps.save_material(db, course_id, md_file.name, md_file.read_bytes())
        deps.process_material(db, saved["material_id"])
        deps.extract_knowledge_points(db, saved["material_id"], course_id)
        logger.info("教材 %s 导入完成 (material_id=%s)", md_file.name, saved["material_id"])


def _serialize_materials(db: Session, course_id: int) -> list[dict]:
    """课程教材摘要列表（material_id / file_name / status）。"""
    materials = db.execute(
        select(CourseMaterial)
        .where(CourseMaterial.course_id == course_id)
        .order_by(CourseMaterial.id)
    ).scalars().all()
    return [
        {"material_id": m.id, "file_name": m.file_name, "status": m.status}
        for m in materials
    ]


def _process_text_material(db: Session, material_id: int) -> None:
    """处理 Markdown 教材：章节提取 → 分块 → 向量化 → 落库（复用 knowledge 服务逻辑）。

    与 knowledge.process_material 的区别仅在文本提取一步：这里直接读取
    Markdown 原文，其余（章节树、分块、Embedding、Milvus、chunk 落库）保持一致。
    """
    from app.core.milvus import add_chunks, get_or_create_collection
    from app.models.course_material import CourseMaterialChunk
    from app.services.embedding import embed_texts

    material = db.get(CourseMaterial, material_id)
    if material is None:
        return

    try:
        text = Path(material.file_path).read_text(encoding="utf-8")
    except OSError as exc:
        logger.error("[seed:%s] 读取教材文件失败: %s", material_id, exc)
        material.status = "failed"
        db.commit()
        return
    if not text.strip():
        material.status = "failed"
        db.commit()
        return

    kb = db.get(CourseKnowledgeBase, material.knowledge_base_id)

    chapter_tree = knowledge_service._extract_chapter_tree(text)
    if chapter_tree and kb is not None:
        kb.chapter_tree_json = json.dumps(chapter_tree, ensure_ascii=False)
        db.commit()

    chunks = knowledge_service._split_chunks(text)
    if not chunks:
        material.status = "failed"
        db.commit()
        return
    chunks = knowledge_service._tag_chunks_with_chapters(chunks, text, chapter_tree)

    get_or_create_collection()
    chunk_texts = [chunk["content"] for chunk in chunks]
    embeddings: list[list[float]] = []
    batch_size = 20
    for start in range(0, len(chunk_texts), batch_size):
        try:
            embeddings.extend(embed_texts(chunk_texts[start:start + batch_size]))
        except Exception as exc:
            logger.error("[seed:%s] 向量化失败: %s", material_id, exc)
            material.status = "failed"
            db.commit()
            return

    vector_ids = [f"chunk_{material.id}_{chunk['index']}" for chunk in chunks]
    add_chunks(
        course_id=material.course_id,
        material_id=material.id,
        chunk_texts=chunk_texts,
        embeddings=embeddings,
        vector_ids=vector_ids,
        page_ranges=[chunk.get("page_range", "") or "" for chunk in chunks],
        token_counts=[chunk.get("token_count", 0) for chunk in chunks],
    )

    for index, chunk in enumerate(chunks):
        db.add(
            CourseMaterialChunk(
                material_id=material.id,
                chunk_index=chunk["index"],
                content=chunk["content"],
                page_range=chunk.get("page_range"),
                token_count=chunk.get("token_count", 0),
                vector_id=vector_ids[index],
                chapter_name=chunk.get("chapter_name"),
            )
        )

    material.status = "completed"
    if kb is not None:
        kb.status = "ready"
    db.commit()
    logger.info("[seed:%s] 教材处理完成，共 %d 个 chunk", material_id, len(chunks))
