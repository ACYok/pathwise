import asyncio
import json
import logging
import re
from difflib import SequenceMatcher

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.graph import (
    KnowledgeEdgeData,
    KnowledgeNodeData,
    create_edges,
    create_nodes,
    delete_course_graph,
    get_session as get_graph_session,
    query_graph_with_direction,
    query_node_detail,
)
from app.models.course_material import CourseKnowledgeBase, CourseMaterial, CourseMaterialChunk
from app.prompts.knowledge_graph import (
    KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT,
    KNOWLEDGE_EXTRACTION_USER_PROMPT,
    PREREQUISITE_INFERENCE_SYSTEM_PROMPT,
    PREREQUISITE_INFERENCE_USER_PROMPT,
)

logger = logging.getLogger(__name__)

MAX_BATCH_CHARS = 12000
MERGE_SIMILARITY_THRESHOLD = 0.85


def extract_and_build_graph(
    db: Session,
    course_id: int,
    knowledge_base_id: int | None = None,
) -> dict:
    if knowledge_base_id:
        kb = db.get(CourseKnowledgeBase, knowledge_base_id)
    else:
        kb = db.execute(
            select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
        ).scalar_one_or_none()

    if not kb:
        return {"node_count": 0, "edge_count": 0, "status": "no_knowledge_base"}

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

    all_nodes: list[dict] = []
    all_edges: list[dict] = []
    for i, (batch_text, chapter_hint) in enumerate(_batch_chunks_with_meta(all_chunks, MAX_BATCH_CHARS)):
        logger.info("Extracting knowledge graph batch %s", i + 1)
        try:
            result = asyncio.run(_extract_batch(batch_text, chapter_hint))
        except Exception as exc:
            logger.warning("Knowledge graph batch %s failed: %s", i + 1, exc)
            continue
        if result:
            all_nodes.extend(result.get("nodes", []))
            all_edges.extend(result.get("edges", []))

    if not all_nodes:
        return {"node_count": 0, "edge_count": 0, "status": "extraction_empty"}

    merged_nodes, merged_edges = _merge_extractions(all_nodes, all_edges)
    chapter_order_map = _validate_and_merge_chapters(db, merged_nodes, kb.id)
    try:
        inferred_edges = asyncio.run(
            _infer_missing_prerequisites(merged_nodes, merged_edges, chapter_order_map)
        )
        merged_edges = _merge_inferred_prerequisite_edges(
            merged_nodes,
            merged_edges,
            inferred_edges,
        )
    except Exception as exc:
        logger.warning("Prerequisite inference failed; using extracted edges only: %s", exc)

    merged_edges, cycle_warnings = _detect_and_break_cycles(merged_nodes, merged_edges)
    for warning in cycle_warnings:
        logger.warning(warning)

    # Save old nodes before deletion for mastery reconciliation
    old_node_map: dict[str, str] = {}  # {node_id: name}
    try:
        with get_graph_session() as session:
            result = session.run(
                "MATCH (n:KnowledgeNode {course_id: $course_id}) RETURN n.node_id AS id, n.name AS name",
                course_id=course_id,
            )
            for record in result:
                old_node_map[record["id"]] = record["name"]
    except Exception as exc:
        logger.warning("Failed to save old nodes for reconciliation: %s", exc)

    with get_graph_session() as session:
        delete_course_graph(session, course_id)
        create_nodes(session, [
            {
                "node_id": node["node_id"],
                "name": node["name"],
                "category": node.get("category", "concept"),
                "description": node.get("description", ""),
                "course_id": course_id,
                "knowledge_base_id": kb.id,
                "chapter_name": node.get("chapter_name") or "",
                "chapter_order": chapter_order_map.get(node.get("chapter_name") or "", 999),
            }
            for node in merged_nodes
        ])
        edge_data: list[KnowledgeEdgeData] = [
            {
                "source_id": edge["source"],
                "target_id": edge["target"],
                "relation": edge.get("relation", "related_to"),
                "description": edge.get("description", ""),
                "weight": float(edge.get("weight", 1.0) or 1.0),
            }
            for edge in merged_edges
        ]
        create_edges(session, edge_data)

    _link_knowledge_points_to_graph(db, merged_nodes, course_id)
    _reconcile_mastery_after_rebuild(db, merged_nodes, old_node_map, course_id)

    return {
        "node_count": len(merged_nodes),
        "edge_count": len(merged_edges),
        "prerequisite_edge_count": sum(1 for e in merged_edges if e.get("relation") == "prerequisite_of"),
        "status": "completed",
    }


def get_graph_data(
    course_id: int,
    db: Session | None = None,
    user_id: int | None = None,
    with_mastery: bool = False,
) -> dict:
    try:
        with get_graph_session() as session:
            data = query_graph_with_direction(session, course_id)
    except Exception as exc:
        logger.warning("Query graph failed: %s", exc)
        return {"nodes": [], "edges": []}
    if with_mastery:
        _merge_mastery_into_graph(data, db, user_id, course_id)
    return data


def get_node_learning_snapshot(db: Session, user_id: int, node_id: str) -> dict:
    from app.models.learning_path import LearningPath, LearningPathNode

    path_node = db.execute(
        select(LearningPathNode)
        .join(LearningPath, LearningPath.id == LearningPathNode.path_id)
        .where(
            LearningPath.user_id == user_id,
            LearningPathNode.knowledge_node_id == node_id,
        )
        .order_by(desc(LearningPathNode.completed_at), desc(LearningPathNode.id))
        .limit(1)
    ).scalar_one_or_none()
    if not path_node:
        return {}

    return {
        "learning_status": path_node.status,
        "suggested_duration": path_node.suggested_duration_minutes,
    }


def _merge_mastery_into_graph(data: dict, db: Session | None, user_id: int | None, course_id: int):
    mastery = {}
    if db is not None and user_id is not None:
        try:
            from app.services.mastery import get_course_mastery

            mastery = get_course_mastery(db, user_id, course_id)
        except Exception as exc:
            logger.warning("Query mastery failed; using defaults: %s", exc)

    # Build name→mastery lookup for fuzzy fallback
    name_mastery: dict[str, dict] = {}
    for _mid, mdata in mastery.items():
        # We don't have the name here, so we skip — fuzzy fallback relies on
        # _reconcile_mastery_after_rebuild having already fixed the IDs.
        pass

    for node in data.get("nodes", []):
        node_id = node.get("id", "")
        item = mastery.get(node_id)
        if item is None and node_id:
            # Fuzzy fallback: try matching by name against all mastery keys
            best_score = 0.0
            best_item = None
            for m_id, m_data in mastery.items():
                score = SequenceMatcher(None, node_id, m_id).ratio()
                if score > best_score and score >= 0.80:
                    best_score = score
                    best_item = m_data
            item = best_item
        node["mastery_score"] = float(item.get("mastery_score", 0.0)) if item else 0.0
        node["mastery_status"] = item.get("mastery_status", "not_started") if item else "not_started"


def get_node_detail(node_id: str) -> dict | None:
    try:
        with get_graph_session() as session:
            return query_node_detail(session, node_id)
    except Exception as exc:
        logger.warning("Query node detail failed: %s", exc)
        return None


def delete_graph(course_id: int):
    with get_graph_session() as session:
        delete_course_graph(session, course_id)


def check_prerequisites(db: Session, course_id: int) -> tuple[bool, str]:
    try:
        from app.core.graph import get_driver

        get_driver()
    except Exception as exc:
        return False, f"Neo4j is unavailable: {exc}"

    kb = db.execute(
        select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
    ).scalar_one_or_none()
    if not kb:
        return False, "No knowledge base found for this course."

    materials = db.execute(
        select(CourseMaterial).where(
            CourseMaterial.knowledge_base_id == kb.id,
            CourseMaterial.status == "completed",
        )
    ).scalars().all()
    if not materials:
        pending = db.execute(
            select(CourseMaterial).where(
                CourseMaterial.knowledge_base_id == kb.id,
                CourseMaterial.status.in_(["uploaded", "parsing"]),
            )
        ).scalars().all()
        if pending:
            return False, f"{len(pending)} materials are still parsing."
        return False, "No completed course materials found."

    return True, "ok"


def _batch_chunks_with_meta(chunks: list, max_chars: int) -> list[tuple[str, str]]:
    batches: list[tuple[str, str]] = []
    current_text = ""
    current_chapters: set[str] = set()
    for chunk in chunks:
        content = chunk.content if hasattr(chunk, "content") else str(chunk)
        chapter_name = getattr(chunk, "chapter_name", None) or ""
        if len(current_text) + len(content) > max_chars and current_text:
            batches.append((current_text, ", ".join(sorted(current_chapters))))
            current_text = content
            current_chapters = {chapter_name} if chapter_name else set()
        else:
            current_text = (current_text + "\n\n" + content).strip()
            if chapter_name:
                current_chapters.add(chapter_name)
    if current_text:
        batches.append((current_text, ", ".join(sorted(current_chapters))))
    return batches


async def _extract_batch(batch_text: str, chapter_hint: str = "") -> dict | None:
    from app.services.llm import chat

    prompt = KNOWLEDGE_EXTRACTION_USER_PROMPT.format(context=batch_text)
    if chapter_hint:
        prompt += f"\n\nChapter hints: {chapter_hint}"
    text = await chat(
        [
            {"role": "system", "content": KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=4096,
    )
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        text = match.group(1)
    return json.loads(text)


async def _infer_missing_prerequisites(
    merged_nodes: list[dict],
    merged_edges: list[dict],
    chapter_order_map: dict[str, int],
) -> list[dict]:
    if len(merged_nodes) < 2:
        return []

    from app.services.llm import chat

    nodes_payload = [
        {
            "node_id": node.get("node_id"),
            "name": node.get("name"),
            "category": node.get("category", "concept"),
            "description": node.get("description", ""),
            "chapter_name": node.get("chapter_name", ""),
            "chapter_order": chapter_order_map.get(node.get("chapter_name") or "", 999),
        }
        for node in merged_nodes
        if node.get("node_id")
    ]
    nodes_payload.sort(key=lambda item: (item["chapter_order"], item.get("chapter_name") or "", item.get("name") or ""))
    existing_payload = [
        {
            "source": edge.get("source"),
            "target": edge.get("target"),
            "description": edge.get("description", ""),
        }
        for edge in merged_edges
        if edge.get("relation") == "prerequisite_of"
    ]

    prompt = PREREQUISITE_INFERENCE_USER_PROMPT.format(
        nodes=json.dumps(nodes_payload, ensure_ascii=False, indent=2),
        existing_prerequisites=json.dumps(existing_payload, ensure_ascii=False, indent=2),
    )
    text = await chat(
        [
            {"role": "system", "content": PREREQUISITE_INFERENCE_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=4096,
    )
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        text = match.group(1)
    result = json.loads(text)
    return result.get("edges", [])


def _merge_extractions(all_nodes: list[dict], all_edges: list[dict]) -> tuple[list[dict], list[dict]]:
    seen: dict[str, dict] = {}
    alias: dict[str, str] = {}
    for node in all_nodes:
        node_id = node.get("node_id", "")
        if not node_id:
            continue
        if node_id in seen:
            _merge_node_data(seen[node_id], node)
            alias[node_id] = node_id
            continue
        matched_id = None
        for existing_id, existing_node in seen.items():
            score = SequenceMatcher(None, node.get("name", ""), existing_node.get("name", "")).ratio()
            if score >= MERGE_SIMILARITY_THRESHOLD:
                matched_id = existing_id
                break
        if matched_id:
            _merge_node_data(seen[matched_id], node)
            alias[node_id] = matched_id
        else:
            seen[node_id] = dict(node)
            alias[node_id] = node_id

    edge_seen: set[tuple[str, str, str]] = set()
    merged_edges: list[dict] = []
    for edge in all_edges:
        source = alias.get(edge.get("source", ""), edge.get("source", ""))
        target = alias.get(edge.get("target", ""), edge.get("target", ""))
        relation = edge.get("relation", "related_to")
        if not source or not target or source not in seen or target not in seen:
            continue
        key = (source, target, relation)
        if key in edge_seen:
            continue
        edge_seen.add(key)
        merged_edges.append({
            "source": source,
            "target": target,
            "relation": relation,
            "description": edge.get("description", ""),
            "weight": float(edge.get("weight", 1.0) or 1.0),
        })

    return list(seen.values()), merged_edges


def _merge_inferred_prerequisite_edges(
    nodes: list[dict],
    existing_edges: list[dict],
    inferred_edges: list[dict],
) -> list[dict]:
    node_ids = {node.get("node_id") for node in nodes if node.get("node_id")}
    merged = [dict(edge) for edge in existing_edges]
    seen = {
        (edge.get("source"), edge.get("target"), edge.get("relation", "related_to"))
        for edge in merged
    }

    for edge in inferred_edges:
        source = edge.get("source")
        target = edge.get("target")
        if not source or not target or source == target:
            continue
        if source not in node_ids or target not in node_ids:
            continue
        key = (source, target, "prerequisite_of")
        if key in seen:
            continue
        seen.add(key)
        merged.append({
            "source": source,
            "target": target,
            "relation": "prerequisite_of",
            "description": edge.get("description", ""),
            "weight": float(edge.get("weight", 0.7) or 0.7),
        })

    return merged


def _merge_node_data(existing: dict, incoming: dict):
    if len(incoming.get("description", "")) > len(existing.get("description", "")):
        existing["description"] = incoming.get("description", "")
    if not existing.get("chapter_name") and incoming.get("chapter_name"):
        existing["chapter_name"] = incoming["chapter_name"]


def _detect_and_break_cycles(nodes: list[dict], edges: list[dict]) -> tuple[list[dict], list[str]]:
    node_ids = {node.get("node_id") for node in nodes if node.get("node_id")}
    kept = [dict(edge) for edge in edges]
    warnings: list[str] = []

    def find_cycle() -> list[dict] | None:
        outgoing: dict[str, list[dict]] = {node_id: [] for node_id in node_ids}
        for edge in kept:
            if (
                edge.get("relation") == "prerequisite_of"
                and edge.get("source") in node_ids
                and edge.get("target") in node_ids
            ):
                outgoing.setdefault(edge["source"], []).append(edge)

        visited: set[str] = set()
        visiting: list[str] = []
        visiting_edges: list[dict] = []

        def dfs(node_id: str) -> list[dict] | None:
            visited.add(node_id)
            visiting.append(node_id)
            for edge in outgoing.get(node_id, []):
                target = edge["target"]
                if target not in visited:
                    visiting_edges.append(edge)
                    found = dfs(target)
                    if found:
                        return found
                    visiting_edges.pop()
                elif target in visiting:
                    start = visiting.index(target)
                    return visiting_edges[start:] + [edge]
            visiting.pop()
            return None

        for node_id in sorted(node_ids):
            if node_id not in visited:
                found = dfs(node_id)
                if found:
                    return found
        return None

    while True:
        cycle = find_cycle()
        if not cycle:
            break
        weakest = min(cycle, key=lambda edge: float(edge.get("weight", 1.0) or 1.0))
        kept.remove(weakest)
        warnings.append(f"Removed prerequisite cycle edge {weakest.get('source')} -> {weakest.get('target')}")

    return kept, warnings


def _validate_and_merge_chapters(db: Session, merged_nodes: list[dict], knowledge_base_id: int) -> dict[str, int]:
    kb = db.get(CourseKnowledgeBase, knowledge_base_id)
    chapter_order_map: dict[str, int] = {}
    if kb and kb.chapter_tree_json:
        try:
            for item in json.loads(kb.chapter_tree_json):
                if item.get("level") == 1:
                    chapter_order_map[item["title"]] = item.get("order", 0)
        except (json.JSONDecodeError, KeyError, TypeError):
            pass

    h1_titles = list(chapter_order_map.keys())
    for node in merged_nodes:
        chapter = node.get("chapter_name", "")
        if not chapter:
            node["chapter_name"] = "Uncategorized"
            continue
        if chapter in h1_titles:
            continue
        best_match = None
        best_score = 0.0
        for title in h1_titles:
            score = SequenceMatcher(None, chapter, title).ratio()
            if score > best_score:
                best_score = score
                best_match = title
        if best_match and best_score >= 0.60:
            node["chapter_name"] = best_match
    return chapter_order_map


def _link_knowledge_points_to_graph(db: Session, merged_nodes: list[dict], course_id: int):
    from app.models.knowledge_point import CourseKnowledgePoint

    kps = db.execute(
        select(CourseKnowledgePoint).where(
            CourseKnowledgePoint.course_id == course_id,
            CourseKnowledgePoint.neo4j_node_id.is_(None),
        )
    ).scalars().all()
    for kp in kps:
        best_node = None
        best_score = 0.0
        for node in merged_nodes:
            score = SequenceMatcher(None, kp.name, node.get("name", "")).ratio()
            if score > best_score:
                best_score = score
                best_node = node
        if best_node and best_score >= 0.80:
            kp.neo4j_node_id = best_node["node_id"]
            kp.status = "linked"
    db.commit()


def _reconcile_mastery_after_rebuild(
    db: Session,
    merged_nodes: list[dict],
    old_node_map: dict[str, str],
    course_id: int,
):
    """After graph rebuild, update mastery records whose knowledge_node_id
    no longer matches any node in the new graph.

    Uses the old_node_map ({old_id: name}) and new merged_nodes to build
    a fuzzy name-based mapping from old IDs to new IDs.
    """
    if not old_node_map or db is None:
        return

    from app.models.mastery import StudentKnowledgeMastery

    # Build old_id → new_id mapping via name matching
    new_nodes_by_name: dict[str, str] = {}  # {name: new_node_id}
    for node in merged_nodes:
        new_nodes_by_name[node.get("name", "")] = node["node_id"]

    new_node_ids = {node["node_id"] for node in merged_nodes}
    old_to_new: dict[str, str] = {}  # {old_id: new_id}

    for old_id, old_name in old_node_map.items():
        if old_id in new_node_ids:
            # ID unchanged, no remapping needed
            continue
        best_new_id = None
        best_score = 0.0
        for new_name, new_id in new_nodes_by_name.items():
            score = SequenceMatcher(None, old_name, new_name).ratio()
            if score > best_score and score >= 0.80:
                best_score = score
                best_new_id = new_id
        if best_new_id:
            old_to_new[old_id] = best_new_id

    if not old_to_new:
        return

    # Update mastery records for this course
    mastery_rows = db.execute(
        select(StudentKnowledgeMastery).where(
            StudentKnowledgeMastery.course_id == course_id,
        )
    ).scalars().all()

    updated = 0
    skipped = 0
    for row in mastery_rows:
        new_id = old_to_new.get(row.knowledge_node_id)
        if new_id and new_id != row.knowledge_node_id:
            # Check if a record with the new_id already exists for the same user
            existing = db.execute(
                select(StudentKnowledgeMastery).where(
                    StudentKnowledgeMastery.user_id == row.user_id,
                    StudentKnowledgeMastery.knowledge_node_id == new_id,
                )
            ).scalar_one_or_none()
            if existing:
                # Merge: keep the higher mastery score
                if (row.mastery_score or 0) > (existing.mastery_score or 0):
                    existing.mastery_score = row.mastery_score
                    existing.status = row.status
                    existing.concept_score = row.concept_score
                    existing.detail_score = row.detail_score
                    existing.application_score = row.application_score
                    existing.attempts = row.attempts
                    existing.last_score = row.last_score
                db.delete(row)
                skipped += 1
            else:
                row.knowledge_node_id = new_id
                updated += 1

    if updated or skipped:
        logger.info(
            "Mastery reconciliation: updated %d records, merged %d duplicates for course %d",
            updated, skipped, course_id,
        )
    db.flush()
