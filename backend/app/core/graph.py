from contextlib import contextmanager
import time
from typing import TypedDict

from neo4j import Driver, GraphDatabase, Session

from app.core.config import settings

_driver: Driver | None = None
_driver_failure_until = 0.0
_driver_failure_message: str | None = None


def get_driver() -> Driver:
    global _driver, _driver_failure_until, _driver_failure_message
    if _driver is not None:
        return _driver

    now = time.monotonic()
    if _driver_failure_until > now:
        retry_after = max(0.0, _driver_failure_until - now)
        raise RuntimeError(
            f"Neo4j recently failed; retry after {retry_after:.1f}s. "
            f"Last error: {_driver_failure_message or 'unknown'}"
        )

    candidate: Driver | None = None
    try:
        candidate = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            connection_timeout=settings.neo4j_connection_timeout_seconds,
        )
        candidate.verify_connectivity()
        _driver = candidate
        _ensure_constraints()
        _driver_failure_until = 0.0
        _driver_failure_message = None
        return _driver
    except Exception as exc:
        if candidate is not None:
            try:
                candidate.close()
            except Exception:
                pass
        _driver = None
        _driver_failure_until = time.monotonic() + settings.neo4j_failure_cache_seconds
        _driver_failure_message = str(exc)
        raise


def _ensure_constraints():
    driver = _driver
    if driver is None:
        return
    with driver.session() as session:
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:KnowledgeNode) REQUIRE n.node_id IS UNIQUE")
        session.run("CREATE INDEX IF NOT EXISTS FOR (n:KnowledgeNode) ON (n.course_id)")
        session.run("CREATE INDEX IF NOT EXISTS FOR ()-[r:RELATION]-() ON (r.relation)")


@contextmanager
def get_session():
    session = get_driver().session()
    try:
        yield session
    finally:
        session.close()


class KnowledgeNodeData(TypedDict):
    node_id: str
    name: str
    category: str
    description: str
    course_id: int
    knowledge_base_id: int
    chapter_name: str
    chapter_order: int


class KnowledgeEdgeData(TypedDict):
    source_id: str
    target_id: str
    relation: str
    description: str
    weight: float


def create_nodes(session: Session, nodes: list[KnowledgeNodeData]):
    if not nodes:
        return
    session.run(
        """
        UNWIND $nodes AS node
        MERGE (n:KnowledgeNode {node_id: node.node_id})
        SET n.name = node.name,
            n.category = node.category,
            n.description = node.description,
            n.course_id = node.course_id,
            n.knowledge_base_id = node.knowledge_base_id,
            n.chapter_name = node.chapter_name,
            n.chapter_order = node.chapter_order
        """,
        nodes=nodes,
    )


def create_edges(session: Session, edges: list[KnowledgeEdgeData]):
    if not edges:
        return
    session.run(
        """
        UNWIND $edges AS edge
        MATCH (a:KnowledgeNode {node_id: edge.source_id})
        MATCH (b:KnowledgeNode {node_id: edge.target_id})
        CREATE (a)-[r:RELATION]->(b)
        SET r.relation = edge.relation,
            r.description = edge.description,
            r.weight = edge.weight
        """,
        edges=[
            {
                "source_id": e["source_id"],
                "target_id": e["target_id"],
                "relation": e["relation"],
                "description": e.get("description", ""),
                "weight": float(e.get("weight", 1.0)),
            }
            for e in edges
        ],
    )


def _node_to_dict(node) -> dict:
    return {
        "id": node["node_id"],
        "name": node["name"],
        "category": node["category"],
        "description": node.get("description"),
        "course_id": node.get("course_id"),
        "chapter_name": node.get("chapter_name"),
        "chapter_order": node.get("chapter_order"),
    }


def _edge_to_dict(source, rel, target) -> dict:
    return {
        "source": source["node_id"],
        "target": target["node_id"],
        "relation": rel.get("relation", ""),
        "description": rel.get("description"),
        "weight": float(rel.get("weight", 1.0)),
    }


def query_full_graph(session: Session, course_id: int) -> dict:
    return query_graph_with_direction(session, course_id)


def query_graph_with_direction(session: Session, course_id: int) -> dict:
    node_result = session.run(
        """
        MATCH (n:KnowledgeNode {course_id: $course_id})
        RETURN n
        """,
        course_id=course_id,
    )
    nodes_map: dict[str, dict] = {}
    for record in node_result:
        node = record["n"]
        nodes_map[node["node_id"]] = _node_to_dict(node)

    edge_result = session.run(
        """
        MATCH (source:KnowledgeNode {course_id: $course_id})-[r:RELATION]->(target:KnowledgeNode {course_id: $course_id})
        RETURN source, r, target
        """,
        course_id=course_id,
    )
    edges = []
    for record in edge_result:
        source = record["source"]
        target = record["target"]
        nodes_map.setdefault(source["node_id"], _node_to_dict(source))
        nodes_map.setdefault(target["node_id"], _node_to_dict(target))
        edges.append(_edge_to_dict(source, record["r"], target))

    return {"nodes": list(nodes_map.values()), "edges": edges}


def _relation_to_dict(node, rel, direction: str) -> dict:
    return {
        "id": node["node_id"],
        "name": node["name"],
        "category": node["category"],
        "relation": rel.get("relation", ""),
        "relation_description": rel.get("description"),
        "weight": float(rel.get("weight", 1.0)),
        "direction": direction,
    }


def query_node_relations(session: Session, node_id: str) -> dict:
    prerequisites: list[dict] = []
    successors: list[dict] = []
    related: list[dict] = []

    result = session.run(
        """
        MATCH (pre:KnowledgeNode)-[r:RELATION]->(:KnowledgeNode {node_id: $node_id})
        WHERE r.relation = 'prerequisite_of'
        RETURN pre, r
        """,
        node_id=node_id,
    )
    for record in result:
        prerequisites.append(_relation_to_dict(record["pre"], record["r"], "in"))

    result = session.run(
        """
        MATCH (:KnowledgeNode {node_id: $node_id})-[r:RELATION]->(succ:KnowledgeNode)
        WHERE r.relation = 'prerequisite_of'
        RETURN succ, r
        """,
        node_id=node_id,
    )
    for record in result:
        successors.append(_relation_to_dict(record["succ"], record["r"], "out"))

    result = session.run(
        """
        MATCH (n:KnowledgeNode {node_id: $node_id})-[r:RELATION]-(other:KnowledgeNode)
        WHERE r.relation <> 'prerequisite_of'
        RETURN other, r, startNode(r).node_id = $node_id AS outgoing
        """,
        node_id=node_id,
    )
    seen: set[tuple[str, str, str]] = set()
    for record in result:
        direction = "out" if record["outgoing"] else "in"
        other = record["other"]
        rel = record["r"]
        key = (other["node_id"], rel.get("relation", ""), direction)
        if key in seen:
            continue
        seen.add(key)
        related.append(_relation_to_dict(other, rel, direction))

    return {
        "prerequisites": prerequisites,
        "successors": successors,
        "related": related,
    }


def query_node_detail(session: Session, node_id: str) -> dict | None:
    result = session.run(
        """
        MATCH (n:KnowledgeNode {node_id: $node_id})
        OPTIONAL MATCH (n)-[r:RELATION]-(neighbor:KnowledgeNode)
        RETURN n, r, neighbor
        """,
        node_id=node_id,
    )
    node_data = None
    neighbors: list[dict] = []
    for record in result:
        node = record["n"]
        if node_data is None:
            node_data = _node_to_dict(node)
        neighbor = record.get("neighbor")
        rel = record.get("r")
        if neighbor and rel:
            neighbors.append({
                "id": neighbor["node_id"],
                "name": neighbor["name"],
                "category": neighbor["category"],
                "relation": rel.get("relation", ""),
                "relation_description": rel.get("description"),
                "weight": float(rel.get("weight", 1.0)),
            })
    if node_data:
        node_data["neighbors"] = neighbors
        node_data.update(query_node_relations(session, node_id))
    return node_data


def delete_course_graph(session: Session, course_id: int):
    session.run(
        """
        MATCH (n:KnowledgeNode {course_id: $course_id})
        DETACH DELETE n
        """,
        course_id=course_id,
    )


def query_nodes_by_chapter(session: Session, course_id: int) -> list[dict]:
    result = session.run(
        """
        MATCH (n:KnowledgeNode {course_id: $course_id})
        RETURN n.chapter_name AS chapter,
               n.chapter_order AS ch_order,
               collect({
                 id: n.node_id,
                 name: n.name,
                 category: n.category,
                 description: n.description
               }) AS nodes
        ORDER BY coalesce(n.chapter_order, 999), n.chapter_name
        """,
        course_id=course_id,
    )
    chapters = []
    for record in result:
        chapters.append({
            "chapter_name": record.get("chapter") or "Uncategorized",
            "chapter_order": record.get("ch_order"),
            "nodes": record.get("nodes", []),
        })
    return chapters
