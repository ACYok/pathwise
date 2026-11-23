"""Milvus Standalone 客户端管理 — 使用 pymilvus 3.x MilvusClient API。

Collection 设计：
  - course_chunks：统一 collection
  - course_id 字段作为 partition_key 实现课程隔离
  - BGE-M3 dense vector 1024 维，COSINE 度量
"""

from pymilvus import DataType, MilvusClient, MilvusException
from pymilvus.milvus_client.index import IndexParams

from app.core.config import settings

COLLECTION_NAME = "course_chunks"
DIM = settings.milvus_dim


def get_client() -> MilvusClient:
    """获取 MilvusClient（轻量，无需管理连接池）。"""
    return MilvusClient(uri=settings.milvus_uri, token=settings.milvus_token or None)


def get_or_create_collection():
    """创建或获取 course_chunks collection。"""
    client = get_client()

    if client.has_collection(COLLECTION_NAME):
        # ensure index
        indexes = client.list_indexes(COLLECTION_NAME)
        if not indexes:
            _create_index(client)
        client.load_collection(COLLECTION_NAME)
        return

    schema = client.create_schema(auto_id=True, enable_dynamic_field=False)
    schema.add_field("id", DataType.INT64, is_primary=True)  # auto_id
    schema.add_field("course_id", DataType.INT64, is_partition_key=True)
    schema.add_field("material_id", DataType.INT64)
    schema.add_field("chunk_index", DataType.INT64)
    schema.add_field("vector_id", DataType.VARCHAR, max_length=200)
    schema.add_field("content", DataType.VARCHAR, max_length=65535)
    schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=DIM)
    schema.add_field("page_range", DataType.VARCHAR, max_length=50)
    schema.add_field("token_count", DataType.INT64)

    client.create_collection(
        COLLECTION_NAME,
        schema=schema,
        description="Course knowledge chunks",
    )
    _create_index(client)
    client.load_collection(COLLECTION_NAME)


def _create_index(client: MilvusClient):
    index_params = IndexParams()
    index_params.add_index(
        field_name="embedding",
        index_type="IVF_FLAT",
        metric_type="COSINE",
        nlist=128,
    )
    client.create_index(COLLECTION_NAME, index_params)


def add_chunks(
    course_id: int,
    material_id: int,
    chunk_texts: list[str],
    embeddings: list[list[float]],
    vector_ids: list[str],
    page_ranges: list[str],
    token_counts: list[int],
):
    """批量写入 chunk 向量。course_id 自动分区。"""
    client = get_client()
    n = len(chunk_texts)
    data = [
        {
            "course_id": course_id,
            "material_id": material_id,
            "chunk_index": i,
            "vector_id": vector_ids[i],
            "content": chunk_texts[i],
            "embedding": embeddings[i],
            "page_range": page_ranges[i],
            "token_count": token_counts[i],
        }
        for i in range(n)
    ]
    client.insert(COLLECTION_NAME, data)


def search_chunks(
    query_embedding: list[float],
    course_id: int,
    top_k: int = 5,
) -> list[dict]:
    """按课程隔离的语义搜索。"""
    client = get_client()
    client.load_collection(COLLECTION_NAME)
    try:
        results = client.search(
            COLLECTION_NAME,
            data=[query_embedding],
            anns_field="embedding",
            limit=top_k,
            filter=f"course_id == {course_id}",
            output_fields=["id", "material_id", "chunk_index", "vector_id", "content", "page_range"],
            search_params={"metric_type": "COSINE", "params": {"nprobe": 16}},
        )
    except MilvusException:
        return []

    out = []
    for hit in results[0] if results else []:
        out.append({
            "id": hit.get("id"),
            "distance": hit.get("distance"),
            "material_id": hit["entity"].get("material_id"),
            "chunk_index": hit["entity"].get("chunk_index"),
            "vector_id": hit["entity"].get("vector_id"),
            "content": hit["entity"].get("content"),
            "page_range": hit["entity"].get("page_range"),
        })
    return out


def delete_course_chunks(course_id: int):
    """删除某个课程的所有向量数据。"""
    client = get_client()
    client.delete(COLLECTION_NAME, filter=f"course_id == {course_id}")


def get_collection_stats() -> dict:
    """获取 collection 统计信息。"""
    client = get_client()
    if not client.has_collection(COLLECTION_NAME):
        return {"exists": False, "num_entities": 0}
    stats = client.get_collection_stats(COLLECTION_NAME)
    return {
        "exists": True,
        "num_entities": stats.get("row_count", 0),
    }
