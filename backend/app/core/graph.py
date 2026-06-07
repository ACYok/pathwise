"""Neo4j 图数据库连接管理，复用 chroma.py 的单例模式。"""
from contextlib import contextmanager
from typing import TypedDict

from neo4j import GraphDatabase, Driver, Session

from app.core.config import settings

_driver: Driver | None = None


def get_driver() -> Driver:
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )
        _driver.verify_connectivity()
        _ensure_constraints()
    return _driver


def _ensure_constraints():
    with get_driver().session() as session:
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:KnowledgeNode) REQUIRE n.node_id IS UNIQUE")
        session.run("CREATE INDEX IF NOT EXISTS FOR (n:KnowledgeNode) ON (n.course_id)")


@contextmanager
def get_session():
    driver = get_driver()
    session = driver.session()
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
    chapter_name: str       # 所属章节标题
    chapter_order: int      # 章节序号


class KnowledgeEdgeData(TypedDict):
    source_id: str
    target_id: str
    relation: str
    description: str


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
            r.description = edge.description
        """,
        edges=[
            {"source_id": e["source_id"], "target_id": e["target_id"],
             "relation": e["relation"], "description": e["description"]}
            for e in edges
        ],
    )


def query_full_graph(session: Session, course_id: int) -> dict:
    result = session.run(
        """
        MATCH (n:KnowledgeNode {course_id: $course_id})
        OPTIONAL MATCH (n)-[r:RELATION]-(m:KnowledgeNode)
        WHERE m.course_id = $course_id
        RETURN n, r, m
        """,
        course_id=course_id,
    )
    nodes_map: dict[str, dict] = {}
    edges_list: list[dict] = []
    seen_edges: set[tuple] = set()

    for record in result:
        n = record["n"]
        if n["node_id"] not in nodes_map:
            nodes_map[n["node_id"]] = {
                "id": n["node_id"],
                "name": n["name"],
                "category": n["category"],
                "description": n.get("description"),
                "course_id": n.get("course_id"),
                "chapter_name": n.get("chapter_name"),
            }
        r = record.get("r")
        m = record.get("m")
        if r and m:
            m_id = m["node_id"]
            if m_id not in nodes_map:
                nodes_map[m_id] = {
                    "id": m_id,
                    "name": m["name"],
                    "category": m["category"],
                    "description": m.get("description"),
                    "course_id": m.get("course_id"),
                    "chapter_name": m.get("chapter_name"),
                }
            edge_key = tuple(sorted([n["node_id"], m_id]) + [r.get("relation", "")])
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                edges_list.append({
                    "source": n["node_id"],
                    "target": m_id,
                    "relation": r.get("relation", ""),
                    "description": r.get("description"),
                })

    return {"nodes": list(nodes_map.values()), "edges": edges_list}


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
        n = record["n"]
        if node_data is None:
            node_data = {
                "id": n["node_id"],
                "name": n["name"],
                "category": n["category"],
                "description": n.get("description"),
                "course_id": n.get("course_id"),
                "chapter_name": n.get("chapter_name"),
            }
        neighbor = record.get("neighbor")
        rel = record.get("r")
        if neighbor and rel:
            neighbors.append({
                "id": neighbor["node_id"],
                "name": neighbor["name"],
                "category": neighbor["category"],
                "relation": rel.get("relation", ""),
                "relation_description": rel.get("description"),
            })
    if node_data:
        node_data["neighbors"] = neighbors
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
    """按章节目录返回知识点节点分组。"""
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
            "chapter_name": record.get("chapter") or "未分类",
            "chapter_order": record.get("ch_order"),
            "nodes": record.get("nodes", []),
        })
    return chapters
