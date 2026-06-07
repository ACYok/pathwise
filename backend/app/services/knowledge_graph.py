"""知识图谱构建服务：从课程材料提取知识点与关系，写入 Neo4j。"""
import asyncio
import logging
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.graph import (
    KnowledgeEdgeData,
    KnowledgeNodeData,
    create_edges,
    create_nodes,
    delete_course_graph,
    get_session as get_graph_session,
    query_full_graph,
    query_node_detail,
)
from app.models.course_material import CourseKnowledgeBase, CourseMaterial, CourseMaterialChunk
from app.prompts.knowledge_graph import KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT, KNOWLEDGE_EXTRACTION_USER_PROMPT
from app.services.llm import extract_json

logger = logging.getLogger(__name__)

MAX_BATCH_CHARS = 12000
MERGE_SIMILARITY_THRESHOLD = 0.85


def extract_and_build_graph(
    db: Session,
    course_id: int,
    knowledge_base_id: int | None = None,
) -> dict:
    """主入口：从课程材料提取知识点并写入 Neo4j。

    1. 查询知识库和材料
    2. 获取所有 chunks
    3. 分批调用 DeepSeek 抽取
    4. 合并去重
    5. 写入 Neo4j
    """
    # 1. 查找知识库
    if knowledge_base_id:
        kb = db.get(CourseKnowledgeBase, knowledge_base_id)
    else:
        kb = db.execute(
            select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
        ).scalar_one_or_none()

    if not kb:
        return {"node_count": 0, "edge_count": 0, "status": "no_knowledge_base"}

    # 2. 获取关联材料的 chunks
    materials = db.execute(
        select(CourseMaterial).where(
            CourseMaterial.knowledge_base_id == kb.id,
            CourseMaterial.status == "completed",
        )
    ).scalars().all()

    if not materials:
        return {"node_count": 0, "edge_count": 0, "status": "no_completed_materials"}

    all_chunks: list[CourseMaterialChunk] = []
    for material in materials:
        chunks = db.execute(
            select(CourseMaterialChunk)
            .where(CourseMaterialChunk.material_id == material.id)
            .order_by(CourseMaterialChunk.chunk_index)
        ).scalars().all()
        all_chunks.extend(chunks)

    if not all_chunks:
        return {"node_count": 0, "edge_count": 0, "status": "no_chunks"}

    # 3. 分批提取（带章节上下文）
    batches = _batch_chunks_with_meta(all_chunks, MAX_BATCH_CHARS)
    all_nodes: list[dict] = []
    all_edges: list[dict] = []

    for i, (batch_text, chapter_hint) in enumerate(batches):
        logger.info(f"Extracting batch {i + 1}/{len(batches)}, chars: {len(batch_text)}, chapters: {chapter_hint[:80]}")
        try:
            result = asyncio.run(_extract_batch(batch_text, chapter_hint))
            if result:
                all_nodes.extend(result.get("nodes", []))
                all_edges.extend(result.get("edges", []))
        except Exception as e:
            logger.warning(f"Batch {i + 1} extraction failed: {e}")
            continue

    if not all_nodes:
        return {"node_count": 0, "edge_count": 0, "status": "extraction_empty"}

    # 4. 合并去重
    merged_nodes, merged_edges = _merge_extractions(all_nodes, all_edges)

    # 4.5 章节交叉验证（S4）：以 MinerU 章节树为准修正 LLM 标注
    chapter_order_map = _validate_and_merge_chapters(db, merged_nodes, kb.id)

    # 5. 写入 Neo4j（先清后写），节点带章节信息
    with get_graph_session() as session:
        delete_course_graph(session, course_id)

        node_data: list[KnowledgeNodeData] = [
            {
                "node_id": n["node_id"],
                "name": n["name"],
                "category": n.get("category", "concept"),
                "description": n.get("description", ""),
                "course_id": course_id,
                "knowledge_base_id": kb.id,
                "chapter_name": n.get("chapter_name") or "",
                "chapter_order": chapter_order_map.get(n.get("chapter_name") or "", 999),
            }
            for n in merged_nodes
        ]
        create_nodes(session, node_data)

        edge_data: list[KnowledgeEdgeData] = [
            {
                "source_id": e["source"],
                "target_id": e["target"],
                "relation": e.get("relation", "related_to"),
                "description": e.get("description", ""),
            }
            for e in merged_edges
        ]
        create_edges(session, edge_data)

    # 6. MySQL CourseKnowledgePoint 联动（S6）：回写 neo4j_node_id
    _link_knowledge_points_to_graph(db, merged_nodes, course_id)

    return {
        "node_count": len(merged_nodes),
        "edge_count": len(merged_edges),
        "status": "completed",
    }


def get_graph_data(course_id: int) -> dict:
    """查询课程完整图谱"""
    try:
        with get_graph_session() as session:
            return query_full_graph(session, course_id)
    except Exception:
        return {"nodes": [], "edges": []}


def get_node_detail(node_id: str) -> dict | None:
    """查询单个节点详情"""
    try:
        with get_graph_session() as session:
            return query_node_detail(session, node_id)
    except Exception:
        return None


def delete_graph(course_id: int):
    """清除课程图谱"""
    with get_graph_session() as session:
        delete_course_graph(session, course_id)


def check_prerequisites(db: Session, course_id: int) -> tuple[bool, str]:
    """检查构建图谱的前置条件：Neo4j 连接 + 已完成材料。"""
    # 检查 Neo4j
    try:
        from app.core.graph import get_driver
        get_driver()
    except Exception as e:
        return False, f"Neo4j 数据库未启动或无法连接，请先启动 Neo4j。错误: {e}"

    # 检查是否有已完成解析的材料
    kb = db.execute(
        select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
    ).scalar_one_or_none()
    if not kb:
        return False, "该课程尚未创建知识库，请先在课程知识库页面上传教材"

    materials = db.execute(
        select(CourseMaterial).where(
            CourseMaterial.knowledge_base_id == kb.id,
            CourseMaterial.status == "completed",
        )
    ).scalars().all()
    if not materials:
        # 检查是否有正在处理中的
        pending = db.execute(
            select(CourseMaterial).where(
                CourseMaterial.knowledge_base_id == kb.id,
                CourseMaterial.status.in_(["uploaded", "parsing"]),
            )
        ).scalars().all()
        if pending:
            return False, f"有 {len(pending)} 个教材正在解析中，请等待解析完成后再构建图谱"
        return False, "没有已完成解析的教材，请先在课程知识库页面上传并解析教材"

    return True, "ok"


# ---- 内部函数 ----


def _batch_chunks_with_meta(
    chunks: list, max_chars: int
) -> list[tuple[str, str]]:
    """将 chunks 按最大字符数分批，同时跟踪每批涉及的章节。

    返回 [(batch_text, chapter_hint), ...]
    """
    batches: list[tuple[str, str]] = []
    current_text = ""
    current_chapters: set[str] = set()
    for chunk in chunks:
        content = chunk.content if hasattr(chunk, "content") else str(chunk)
        ch_name = getattr(chunk, "chapter_name", None) or ""
        if len(current_text) + len(content) > max_chars and current_text:
            hint = ", ".join(sorted(c for c in current_chapters if c))
            batches.append((current_text, hint))
            current_text = content
            current_chapters = {ch_name} if ch_name else set()
        else:
            current_text = (current_text + "\n\n" + content).strip()
            if ch_name:
                current_chapters.add(ch_name)
    if current_text:
        hint = ", ".join(sorted(c for c in current_chapters if c))
        batches.append((current_text, hint))
    return batches


async def _extract_batch(batch_text: str, chapter_hint: str = "") -> dict | None:
    """调用 DeepSeek 抽取一批文本的知识点。"""
    import json
    import re

    from app.services.llm import chat

    prompt = KNOWLEDGE_EXTRACTION_USER_PROMPT.format(context=batch_text)
    if chapter_hint:
        prompt += f"\n\n提示：以下文本主要来自以下章节，请优先将知识点归入这些章节：\n{chapter_hint}"
    messages = [
        {"role": "system", "content": KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    text = await chat(messages, temperature=0.1, max_tokens=4096)
    json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if json_match:
        text = json_match.group(1)
    return json.loads(text)


def _merge_extractions(all_nodes: list[dict], all_edges: list[dict]) -> tuple[list[dict], list[dict]]:
    """跨批次合并去重节点和边。"""
    # 节点去重
    seen: dict[str, dict] = {}
    for node in all_nodes:
        node_id = node.get("node_id", "")
        if not node_id:
            continue
        if node_id in seen:
            existing = seen[node_id]
            if len(node.get("description", "")) > len(existing.get("description", "")):
                existing["description"] = node["description"]
            # 保留有章节信息的那个
            if not existing.get("chapter_name") and node.get("chapter_name"):
                existing["chapter_name"] = node["chapter_name"]
        else:
            merged = False
            for existing_id, existing_node in seen.items():
                name_sim = SequenceMatcher(None, node.get("name", ""), existing_node.get("name", "")).ratio()
                if name_sim >= MERGE_SIMILARITY_THRESHOLD:
                    if len(node.get("description", "")) > len(existing_node.get("description", "")):
                        existing_node["description"] = node["description"]
                    if not existing_node.get("chapter_name") and node.get("chapter_name"):
                        existing_node["chapter_name"] = node["chapter_name"]
                    merged = True
                    break
            if not merged:
                seen[node_id] = dict(node)

    valid_node_ids = set(seen.keys())

    # 边去重
    edge_seen: set[tuple] = set()
    merged_edges: list[dict] = []
    for edge in all_edges:
        source = edge.get("source", "")
        target = edge.get("target", "")
        if not source or not target:
            continue
        if source not in valid_node_ids or target not in valid_node_ids:
            continue
        key = (source, target, edge.get("relation", ""))
        if key not in edge_seen:
            edge_seen.add(key)
            merged_edges.append(edge)

    return list(seen.values()), merged_edges


# ---- 章节交叉验证 (S4) ----


def _validate_and_merge_chapters(
    db: Session,
    merged_nodes: list[dict],
    knowledge_base_id: int,
) -> dict[str, int]:
    """以 MinerU 解析的章节树为准，交叉验证 LLM 标注的章节名。

    优先级：MinerU 章节树 > LLM 标注 > "未分类"

    返回 {chapter_name: chapter_order} 映射表。
    """
    import json as _json
    from difflib import SequenceMatcher as Sm

    # 读取 MinerU 章节树
    kb = db.get(CourseKnowledgeBase, knowledge_base_id)
    chapter_tree: list[dict] = []
    chapter_order_map: dict[str, int] = {}
    if kb and kb.chapter_tree_json:
        try:
            chapter_tree = _json.loads(kb.chapter_tree_json)
            for item in chapter_tree:
                if item["level"] == 1:
                    chapter_order_map[item["title"]] = item.get("order", 0)
        except (_json.JSONDecodeError, KeyError):
            pass

    h1_titles = list(chapter_order_map.keys())

    for node in merged_nodes:
        llm_chapter = node.get("chapter_name", "")
        if not llm_chapter:
            # LLM 未标注 → 标记为"未分类"
            node["chapter_name"] = "未分类"
            continue

        # 精确匹配 MinerU 章节标题
        if llm_chapter in h1_titles:
            continue

        # 模糊匹配
        best_match = None
        best_score = 0.0
        for title in h1_titles:
            score = Sm(None, llm_chapter, title).ratio()
            if score > best_score:
                best_score = score
                best_match = title

        if best_match and best_score >= 0.60:
            node["chapter_name"] = best_match
        elif h1_titles:
            # 匹配不上 → 保留 LLM 标注但 warn
            logger.debug(
                f"Chapter '{llm_chapter}' not found in MinerU tree, "
                f"keeping as-is (closest: {best_match}, score: {best_score:.2f})"
            )

    return chapter_order_map


# ---- MySQL 联动 (S6) ----


def _link_knowledge_points_to_graph(
    db: Session,
    merged_nodes: list[dict],
    course_id: int,
):
    """将 Neo4j 节点 ID 回写到 MySQL CourseKnowledgePoint 表。

    通过名称精确匹配或模糊匹配关联。
    """
    from difflib import SequenceMatcher as Sm
    from app.models.knowledge_point import CourseKnowledgePoint

    # 查询该课程所有未关联的知识点
    kps = db.execute(
        select(CourseKnowledgePoint).where(
            CourseKnowledgePoint.course_id == course_id,
            CourseKnowledgePoint.neo4j_node_id.is_(None),
        )
    ).scalars().all()

    if not kps:
        return

    for kp in kps:
        best_node = None
        best_score = 0.0
        for node in merged_nodes:
            score = Sm(None, kp.name, node.get("name", "")).ratio()
            if score > best_score:
                best_score = score
                best_node = node

        if best_node and best_score >= 0.80:
            kp.neo4j_node_id = best_node["node_id"]
            kp.status = "linked"
            logger.info(f"Linked KP '{kp.name}' → Neo4j '{best_node['node_id']}' (score={best_score:.2f})")

    db.commit()
