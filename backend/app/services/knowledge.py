import io as io_mod
import os
import re
import time
import uuid
import zipfile

import PyPDF2
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.chroma import add_chunks, get_or_create_collection, search_chunks
from app.core.config import settings
from app.models.course_material import CourseKnowledgeBase, CourseMaterial, CourseMaterialChunk
from app.services.embedding import embed_query, embed_texts

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
MATERIALS_DIR = os.path.join(BASE_DIR, "storage", "materials")


def ensure_storage():
    os.makedirs(MATERIALS_DIR, exist_ok=True)


def save_material(db: Session, course_id: int, file_name: str, file_content: bytes) -> dict:
    """保存上传文件并创建材料记录（快速，立即返回）"""
    ensure_storage()
    file_path = os.path.join(MATERIALS_DIR, f"{uuid.uuid4().hex}_{file_name}")
    with open(file_path, "wb") as f:
        f.write(file_content)

    kb = db.execute(
        select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
    ).scalar_one_or_none()
    if not kb:
        kb = CourseKnowledgeBase(course_id=course_id, name=f"课程知识库{course_id}", status="building")
        db.add(kb)
        db.flush()

    material = CourseMaterial(
        course_id=course_id,
        knowledge_base_id=kb.id,
        file_name=file_name,
        file_path=file_path,
        file_type=file_name.rsplit(".", 1)[-1].lower(),
        file_size=len(file_content),
        status="uploaded",
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    return {
        "material_id": material.id,
        "file_name": material.file_name,
        "chunk_count": 0,
        "status": "uploaded",
    }


def process_material(db: Session, material_id: int):
    """后台处理：MinerU 解析 → 分块 → 向量化"""
    material = db.get(CourseMaterial, material_id)
    if not material:
        return

    material.status = "parsing"
    db.commit()

    # MinerU 结构化解析
    file_path = material.file_path
    file_name = material.file_name
    final_text = _mineru_parse(file_path, file_name)

    # MinerU 失败则回退到 PyPDF2
    if not final_text:
        try:
            final_text = _extract_pdf_text(file_path)
        except Exception:
            final_text = ""

    if not final_text:
        material.status = "failed"
        db.commit()
        return

    # 分块
    chunks = _split_chunks(final_text)
    if not chunks:
        material.status = "failed"
        db.commit()
        return

    # 向量化写 ChromaDB
    collection = get_or_create_collection("course_chunks")
    chunk_texts = [c["content"] for c in chunks]
    embeddings = embed_texts(chunk_texts)
    chunk_ids = [f"chunk_{material.id}_{c['index']}" for c in chunks]

    add_chunks(
        collection,
        ids=chunk_ids,
        documents=chunk_texts,
        embeddings=embeddings,
        metadatas=[{"material_id": str(material.id), "chunk_index": str(c["index"])} for c in chunks],
    )

    # 写入 MySQL
    for i, c in enumerate(chunks):
        db.add(CourseMaterialChunk(
            material_id=material.id,
            chunk_index=c["index"],
            content=c["content"],
            page_range=c.get("page_range"),
            token_count=c.get("token_count", 0),
            vector_id=chunk_ids[i],
        ))

    material.status = "completed"
    kb = db.get(CourseKnowledgeBase, material.knowledge_base_id)
    if kb:
        kb.status = "ready"
    db.commit()


def search_knowledge(db: Session, query: str, top_k: int = 5) -> list[dict]:
    """混合检索：ChromaDB 语义召回 + MySQL 关键词补充"""
    seen_ids: set[int] = set()
    chunks_out: list[dict] = []

    # 1. ChromaDB 语义召回
    collection = get_or_create_collection("course_chunks")
    if collection.count() > 0:
        query_embedding = embed_query(query)
        results = search_chunks(collection, query_embedding, top_k=top_k)
        if results.get("ids") and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                chunk_id = int(doc_id.split("_")[2])
                chunk = db.get(CourseMaterialChunk, chunk_id)
                if chunk:
                    seen_ids.add(chunk_id)
                    dist = results["distances"][0][i] if results.get("distances") else 0
                    material = db.get(CourseMaterial, chunk.material_id)
                    chunks_out.append(_format_chunk(chunk, material, query, round(1 - dist, 4)))

    # 2. MySQL 关键词补充（填补语义召回的不足）
    if len(chunks_out) < top_k:
        keywords = query.split()
        conditions = []
        for kw in keywords:
            conditions.append(CourseMaterialChunk.content.contains(kw))
        if conditions:
            from sqlalchemy import or_
            keyword_chunks = db.execute(
                select(CourseMaterialChunk)
                .where(or_(*conditions))
                .limit(top_k * 2)
            ).scalars().all()
            for chunk in keyword_chunks:
                if chunk.id not in seen_ids and len(chunks_out) < top_k:
                    seen_ids.add(chunk.id)
                    material = db.get(CourseMaterial, chunk.material_id)
                    chunks_out.append(_format_chunk(chunk, material, query, 0.5))

    return chunks_out


def _format_chunk(chunk, material, query: str, score: float) -> dict:
    return {
        "chunk_id": chunk.id,
        "content": _highlight(chunk.content, query),
        "page_range": chunk.page_range,
        "material_name": material.file_name if material else "",
        "score": score,
    }


def list_materials(db: Session) -> list[dict]:
    materials = db.execute(select(CourseMaterial).order_by(CourseMaterial.uploaded_at.desc())).scalars().all()
    return [
        {
            "id": m.id,
            "file_name": m.file_name,
            "file_type": m.file_type,
            "file_size": m.file_size,
            "status": m.status,
            "uploaded_at": m.uploaded_at.isoformat() if m.uploaded_at else "",
        }
        for m in materials
    ]


# ---- 内部函数 ----


def _extract_pdf_text(file_path: str) -> str:
    """PyPDF2 提取文本"""
    text_parts = []
    with open(file_path, "rb") as f:
        reader = PyPDF2.PdfReader(f)
        for page in reader.pages:
            t = page.extract_text()
            if t:
                text_parts.append(t)
    return "\n\n".join(text_parts)


def _mineru_parse(file_path: str, file_name: str) -> str | None:
    """调用 MinerU API 解析 PDF。

    流程：1)获取上传URL 2)上传文件 3)轮询结果 4)下载ZIP提取Markdown。
    """
    token = settings.mineru_api_token
    if not token:
        return None

    try:
        base = settings.mineru_base_url
        headers = {"Authorization": f"Bearer {token}"}
        file_size = os.path.getsize(file_path)

        # 1. 获取预签名上传 URL
        resp = requests.post(
            f"{base}/api/v4/file-urls/batch",
            json={"files": [{"name": file_name, "size": file_size}]},
            headers={**headers, "Content-Type": "application/json"},
            timeout=30,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        if data.get("code") != 0:
            return None
        upload_url = data["data"]["file_urls"][0]
        batch_id = data["data"]["batch_id"]

        # 2. PUT 上传文件
        with open(file_path, "rb") as f:
            put_resp = requests.put(upload_url, data=f, timeout=120)
        if put_resp.status_code not in (200, 204):
            return None

        # 3. 轮询结果（最多等 120s）
        for _ in range(24):
            time.sleep(5)
            poll_resp = requests.get(
                f"{base}/api/v4/extract-results/batch/{batch_id}",
                headers=headers,
                timeout=10,
            )
            if poll_resp.status_code != 200:
                continue
            poll_data = poll_resp.json()
            if poll_data.get("code") != 0:
                continue
            results = poll_data.get("data", {}).get("extract_result", [])
            if not results:
                continue
            state = results[0].get("state", "")
            if state == "done":
                zip_url = results[0].get("full_zip_url", "")
                if zip_url:
                    zip_resp = requests.get(zip_url, timeout=60)
                    if zip_resp.status_code == 200:
                        with zipfile.ZipFile(io_mod.BytesIO(zip_resp.content)) as zf:
                            for name in zf.namelist():
                                if name.endswith(".md"):
                                    return zf.read(name).decode("utf-8", errors="replace")
                break
            elif state == "failed":
                break

    except Exception:
        pass
    return None


def _split_chunks(text: str, max_chars: int = 500) -> list[dict]:
    """按段落 + 长度做语义分块"""
    paragraphs = re.split(r"\n\s*\n", text)
    chunks = []
    buf = ""
    buf_start = 0
    idx = 0
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(buf) + len(para) > max_chars and buf:
            chunks.append({"index": idx, "content": buf, "token_count": len(buf)})
            idx += 1
            buf = para
        else:
            buf = (buf + "\n\n" + para).strip()
    if buf:
        chunks.append({"index": idx, "content": buf, "token_count": len(buf)})
    return chunks


def _highlight(text: str, query: str) -> str:
    for word in query.split():
        text = re.sub(f"({re.escape(word)})", r"**\1**", text, flags=re.IGNORECASE)
    return text[:500]
