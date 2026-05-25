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

    # 3. 分批提取
    batches = _batch_chunks([c.content for c in all_chunks], MAX_BATCH_CHARS)
    all_nodes: list[dict] = []
    all_edges: list[dict] = []

    for i, batch_text in enumerate(batches):
        logger.info(f"Extracting batch {i + 1}/{len(batches)}, chars: {len(batch_text)}")
        try:
            result = asyncio.run(_extract_batch(batch_text))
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

    # 5. 写入 Neo4j（先清后写）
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


def _batch_chunks(contents: list[str], max_chars: int) -> list[str]:
    """将 chunks 按最大字符数分批，保持材料上下文的连贯性。"""
    batches = []
    current_batch = ""
    for content in contents:
        if len(current_batch) + len(content) > max_chars and current_batch:
            batches.append(current_batch)
            current_batch = content
        else:
            current_batch = (current_batch + "\n\n" + content).strip()
    if current_batch:
        batches.append(current_batch)
    return batches


async def _extract_batch(batch_text: str) -> dict | None:
    """调用 DeepSeek 抽取一批文本的知识点。"""
    import json
    import re

    from app.services.llm import chat

    prompt = KNOWLEDGE_EXTRACTION_USER_PROMPT.format(context=batch_text)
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
            # 合并描述，取更长的
            existing = seen[node_id]
            if len(node.get("description", "")) > len(existing.get("description", "")):
                existing["description"] = node["description"]
        else:
            # 检查是否有模糊匹配的节点
            merged = False
            for existing_id, existing_node in seen.items():
                name_sim = SequenceMatcher(None, node.get("name", ""), existing_node.get("name", "")).ratio()
                if name_sim >= MERGE_SIMILARITY_THRESHOLD:
                    if len(node.get("description", "")) > len(existing_node.get("description", "")):
                        existing_node["description"] = node["description"]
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
