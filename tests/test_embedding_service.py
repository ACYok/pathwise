import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_embed_query_calls_siliconflow(monkeypatch):
    from app.services import embedding

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        return _FakeResponse({"data": [{"index": 0, "embedding": [0.4, 0.5]}]})

    monkeypatch.setattr(embedding.requests, "post", fake_post)

    assert embedding.embed_query("gradient") == [0.4, 0.5]
    assert captured["json"]["model"] == "BAAI/bge-m3"
    assert captured["json"]["input"] == ["gradient"]
    assert captured["url"].endswith("/embeddings")


def test_embed_texts_preserves_order(monkeypatch):
    from app.services import embedding

    def fake_post(url, headers=None, json=None, timeout=None):
        texts = json["input"]
        return _FakeResponse(
            {"data": [{"index": i, "embedding": [float(i)]} for i in range(len(texts))]}
        )

    monkeypatch.setattr(embedding.requests, "post", fake_post)

    assert embedding.embed_texts(["a", "b", "c"]) == [[0.0], [1.0], [2.0]]
