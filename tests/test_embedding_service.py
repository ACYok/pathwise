import sys
import types
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def test_embedding_model_falls_back_to_sentence_transformer(monkeypatch):
    from app.services import embedding

    class BrokenFlagModel:
        def __init__(self, *_args, **_kwargs):
            raise TypeError("XLMRobertaModel.__init__() got an unexpected keyword argument 'dtype'")

    class FakeSentenceTransformer:
        def __init__(self, model_path):
            self.model_path = model_path

        def encode(self, texts, normalize_embeddings=False):
            assert texts == ["machine learning"]
            assert normalize_embeddings is True
            return [[0.1, 0.2, 0.3]]

    monkeypatch.setitem(sys.modules, "FlagEmbedding", types.SimpleNamespace(BGEM3FlagModel=BrokenFlagModel))
    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        types.SimpleNamespace(SentenceTransformer=FakeSentenceTransformer),
    )
    monkeypatch.setattr(embedding, "_model", None)

    assert embedding.embed_texts(["machine learning"]) == [[0.1, 0.2, 0.3]]


def test_embedding_model_prefers_flag_embedding(monkeypatch):
    from app.services import embedding

    class FakeFlagModel:
        def __init__(self, model_path, use_fp16=False):
            self.model_path = model_path
            self.use_fp16 = use_fp16

        def encode(self, texts, return_dense=True, return_sparse=False, return_colbert_vecs=False):
            assert texts == ["gradient"]
            assert return_dense is True
            assert return_sparse is False
            assert return_colbert_vecs is False
            return {"dense_vecs": types.SimpleNamespace(tolist=lambda: [[0.4, 0.5]])}

    monkeypatch.setitem(sys.modules, "FlagEmbedding", types.SimpleNamespace(BGEM3FlagModel=FakeFlagModel))
    monkeypatch.setattr(embedding, "_model", None)

    assert embedding.embed_query("gradient") == [0.4, 0.5]
