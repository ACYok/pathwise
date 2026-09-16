"""向量化服务 — 硅基流动 BGE-M3 Embedding API。"""
import logging

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

_BATCH_SIZE = 32  # 单次 API 调用的最大文本条数


def _embed_batch(texts: list[str]) -> list[list[float]]:
    """调用硅基流动 embedding API，返回与输入顺序一致的向量列表。"""
    resp = requests.post(
        f"{settings.embedding_api_base_url}/embeddings",
        headers={
            "Authorization": f"Bearer {settings.embedding_api_key}",
            "Content-Type": "application/json",
        },
        json={"model": settings.embedding_model, "input": texts},
        timeout=60,
    )
    resp.raise_for_status()
    items = sorted(resp.json()["data"], key=lambda item: item.get("index", 0))
    return [item["embedding"] for item in items]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量向量化（自动分批）。"""
    if not texts:
        return []
    vectors: list[list[float]] = []
    for i in range(0, len(texts), _BATCH_SIZE):
        vectors.extend(_embed_batch(texts[i : i + _BATCH_SIZE]))
    return vectors


def embed_query(text: str) -> list[float]:
    """单条查询向量化。"""
    return _embed_batch([text])[0]
