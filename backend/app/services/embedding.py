"""向量化服务 — BGE-M3 本地模型"""
import os
import threading
import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "storage", "models", "bge-m3"
)

_model = None
_lock = threading.Lock()


def get_model():
    global _model
    if _model is not None:
        return _model
    with _lock:
        if _model is not None:
            return _model
        os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
        _model = _load_model()
        return _model


def _load_model():
    try:
        from FlagEmbedding import BGEM3FlagModel

        return BGEM3FlagModel(MODEL_PATH, use_fp16=True)
    except Exception as exc:
        logger.warning("FlagEmbedding BGE-M3 load failed, falling back to SentenceTransformer: %s", exc)

    from sentence_transformers import SentenceTransformer

    return _SentenceTransformerDenseAdapter(SentenceTransformer(MODEL_PATH))


class _SentenceTransformerDenseAdapter:
    def __init__(self, model: Any):
        self.model = model

    def encode(
        self,
        texts: list[str],
        return_dense: bool = True,
        return_sparse: bool = False,
        return_colbert_vecs: bool = False,
    ) -> dict[str, Any]:
        vectors = self.model.encode(texts, normalize_embeddings=True)
        return {"dense_vecs": np.asarray(vectors)}


def embed_texts(texts: list[str]) -> list[list[float]]:
    model = get_model()
    output = model.encode(texts, return_dense=True, return_sparse=False, return_colbert_vecs=False)
    return output["dense_vecs"].tolist()


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
