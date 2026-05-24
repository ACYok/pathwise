"""向量化服务 — BGE-M3 本地模型"""
import os
import threading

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
        from FlagEmbedding import BGEM3FlagModel
        _model = BGEM3FlagModel(MODEL_PATH, use_fp16=True)
        return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    model = get_model()
    output = model.encode(texts, return_dense=True, return_sparse=False, return_colbert_vecs=False)
    return output["dense_vecs"].tolist()


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
