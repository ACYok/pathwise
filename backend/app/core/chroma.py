import os

import chromadb
from chromadb.config import Settings as ChromaSettings

CHROMA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "storage", "chroma")

_client = None


def get_chroma_client() -> chromadb.Client:
    global _client
    if _client is None:
        os.makedirs(CHROMA_PATH, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=CHROMA_PATH,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _client


def get_or_create_collection(name: str = "course_chunks"):
    client = get_chroma_client()
    return client.get_or_create_collection(name=name)


def add_chunks(collection, ids: list[str], documents: list[str], embeddings: list[list[float]], metadatas: list[dict] = None):
    """批量添加 chunk 到 ChromaDB"""
    if ids:
        collection.add(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)


def search_chunks(collection, query_embedding: list[float], top_k: int = 5):
    """语义搜索"""
    results = collection.query(query_embeddings=[query_embedding], n_results=top_k)
    return results
