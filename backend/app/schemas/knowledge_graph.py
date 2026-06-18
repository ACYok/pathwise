from pydantic import BaseModel, Field


class KnowledgeNodeResponse(BaseModel):
    id: str
    name: str
    category: str
    description: str | None = None
    course_id: int | None = None


class KnowledgeEdgeResponse(BaseModel):
    source: str
    target: str
    relation: str
    description: str | None = None


class GraphDataResponse(BaseModel):
    nodes: list[KnowledgeNodeResponse]
    edges: list[KnowledgeEdgeResponse]


class NodeDetailResponse(BaseModel):
    id: str
    name: str
    category: str
    description: str | None = None
    course_id: int | None = None
    neighbors: list[dict] = []


class BuildGraphRequest(BaseModel):
    course_id: int = Field(..., ge=1)
    knowledge_base_id: int | None = None


class BuildGraphResponse(BaseModel):
    node_count: int
    edge_count: int
    status: str
