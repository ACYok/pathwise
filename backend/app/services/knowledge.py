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

from app.core.milvus import add_chunks, get_or_create_collection, search_chunks, get_collection_stats
from app.core.config import settings
from app.models.course_material import CourseKnowledgeBase, CourseMaterial, CourseMaterialChunk
from app.services.embedding import embed_query, embed_texts

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
MATERIALS_DIR = os.path.join(BASE_DIR, "storage", "materials")


def ensure_storage():
    os.makedirs(MATERIALS_DIR, exist_ok=True)


def save_material(db: Session, course_id: int, file_name: str, file_content: bytes) -> dict:
    """保存上传文件并创建材料记录（快速，立即返回）。
    如果课程不存在则自动创建。"""
    ensure_storage()
    file_path = os.path.join(MATERIALS_DIR, f"{uuid.uuid4().hex}_{file_name}")
    with open(file_path, "wb") as f:
        f.write(file_content)

    # 自动创建课程（如果不存在）
    from app.models.student_profile import Course as CourseModel
    course = db.get(CourseModel, course_id)
    if not course:
        # 从文件名推断课程名
        inferred_name = file_name.rsplit(".", 1)[0][:50] or f"课程{course_id}"
        course = CourseModel(id=course_id, name=inferred_name, status="active")
        db.add(course)
        db.flush()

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

    # 向量化写 Milvus
    get_or_create_collection()
    chunk_texts = [c["content"] for c in chunks]
    embeddings = embed_texts(chunk_texts)
    chunk_ids = [f"chunk_{material.id}_{c['index']}" for c in chunks]
    page_ranges = [c.get("page_range", "") or "" for c in chunks]
    token_counts = [c.get("token_count", 0) for c in chunks]

    add_chunks(
        course_id=material.course_id,
        material_id=material.id,
        chunk_texts=chunk_texts,
        embeddings=embeddings,
        vector_ids=chunk_ids,
        page_ranges=page_ranges,
        token_counts=token_counts,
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

    # 后台提取结构化知识点
    _extract_knowledge_points(db, material.id, material.course_id)


def _extract_knowledge_points(db: Session, material_id: int, course_id: int):
    """从教材 chunks 中 LLM 提取结构化知识点。"""
    import asyncio
    from app.models.knowledge_point import CourseKnowledgePoint
    from app.services.llm import chat as llm_chat
    import json as json_mod

    material = db.get(CourseMaterial, material_id)
    if not material:
        return

    # 获取所有 chunks
    chunks = db.execute(
        select(CourseMaterialChunk)
        .where(CourseMaterialChunk.material_id == material_id)
        .order_by(CourseMaterialChunk.chunk_index)
    ).scalars().all()

    if not chunks:
        return

    # 汇总文本（取前 8000 字避免 token 超限）
    combined = "\n\n".join([c.content for c in chunks])[:8000]

    prompt = _KP_EXTRACTION_PROMPT.format(text=combined)
    try:
        response_text = asyncio.run(llm_chat([{"role": "user", "content": prompt}], temperature=0.2))
        result = json_mod.loads(response_text)
    except (json_mod.JSONDecodeError, ValueError):
        return

    # 写入知识点
    chapters = result.get("chapters", []) if isinstance(result, dict) else []
    if not chapters:
        # 兼容直接返回数组的格式
        if isinstance(result, list):
            for i, kp in enumerate(result):
                _save_knowledge_point(db, course_id, material_id, kp, i, chapter_name="")
        return

    order = 0
    for ch in chapters:
        chapter_name = ch.get("chapter", "") if isinstance(ch, dict) else ""
        points = ch.get("points", []) if isinstance(ch, dict) else []
        for kp in points:
            _save_knowledge_point(db, course_id, material_id, kp, order, chapter_name)
            order += 1


def _save_knowledge_point(
    db: Session, course_id: int, material_id: int,
    data: dict, order: int, chapter_name: str,
):
    """保存单条知识点。"""
    from app.models.knowledge_point import CourseKnowledgePoint
    import json as json_mod

    kp = CourseKnowledgePoint(
        course_id=course_id,
        material_id=material_id,
        chapter_name=chapter_name or data.get("chapter", ""),
        name=data.get("name", "") or data.get("title", ""),
        category=data.get("category", ""),
        summary=data.get("summary", "") or data.get("description", ""),
        key_concepts=json_mod.dumps(data.get("key_concepts", []), ensure_ascii=False) if data.get("key_concepts") else None,
        prerequisites=json_mod.dumps(data.get("prerequisites", []), ensure_ascii=False) if data.get("prerequisites") else None,
        page_range=data.get("page_range", ""),
        order_index=order,
        status="parsed",
    )
    db.add(kp)
    db.commit()


_KP_EXTRACTION_PROMPT = """你是一个课程知识库解析器。从以下教材文本中提取结构化的知识点。

教材文本：
{text}

请严格输出 JSON 格式（不要 markdown 代码块），结构如下：
{{
  "chapters": [
    {{
      "chapter": "章节名称",
      "points": [
        {{
          "name": "知识点名称",
          "category": "concept/technique/algorithm/theory/tool",
          "summary": "200-500字Markdown摘要，聚合相关chunk内容",
          "key_concepts": ["核心概念1", "核心概念2"],
          "prerequisites": ["前置知识1"],
          "page_range": "页码范围"
        }}
      ]
    }}
  ]
}}

规则：
- 按章节目录组织知识点
- category 从 concept(概念)、technique(技术)、algorithm(算法)、theory(理论)、tool(工具) 中选择
- 每个章节提取 3-8 个知识点
- key_concepts 和 prerequisites 用中文短语
- 只输出 JSON"""


def search_knowledge(db: Session, query: str, course_id: int = 0, top_k: int = 5) -> list[dict]:
    """混合检索：Milvus 语义召回（按 course_id 隔离） + MySQL 关键词补充"""
    from app.models.course_material import CourseMaterial
    seen_ids: set[int] = set()
    chunks_out: list[dict] = []

    # 1. Milvus 语义召回（按课程过滤）
    get_or_create_collection()
    stats = get_collection_stats()
    if stats.get("num_entities", 0) > 0 and course_id > 0:
        query_embedding = embed_query(query)
        results = search_chunks(query_embedding, course_id=course_id, top_k=top_k)
        for r in results:
            vector_id = r.get("vector_id", "")
            try:
                chunk_id = int(vector_id.split("_")[2])
            except (IndexError, ValueError):
                continue
            chunk = db.get(CourseMaterialChunk, chunk_id)
            if chunk:
                seen_ids.add(chunk_id)
                material = db.get(CourseMaterial, chunk.material_id)
                score = round(r.get("distance", 0), 4)
                chunks_out.append(_format_chunk(chunk, material, query, score))

    # 2. MySQL 关键词补充（填补语义召回不足）
    if len(chunks_out) < top_k:
        keywords = query.split()
        conditions = []
        for kw in keywords:
            conditions.append(CourseMaterialChunk.content.contains(kw))
        if conditions:
            from sqlalchemy import or_
            query_stmt = select(CourseMaterialChunk).where(or_(*conditions))
            if course_id > 0:
                query_stmt = query_stmt.join(
                    CourseMaterial, CourseMaterialChunk.material_id == CourseMaterial.id
                ).where(CourseMaterial.course_id == course_id)
            keyword_chunks = db.execute(query_stmt.limit(top_k * 2)).scalars().all()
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


def list_materials(db: Session, course_id: int = 0) -> list[dict]:
    query = select(CourseMaterial).order_by(CourseMaterial.uploaded_at.desc())
    if course_id > 0:
        query = query.where(CourseMaterial.course_id == course_id)
    materials = db.execute(query).scalars().all()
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


def delete_material(db: Session, material_id: int):
    """删除教材及其关联数据：文件、chunk、Milvus 向量、知识点。"""
    import os as os_mod

    material = db.get(CourseMaterial, material_id)
    if not material:
        return

    course_id = material.course_id

    # 1. 删除知识点
    from app.models.knowledge_point import CourseKnowledgePoint
    from sqlalchemy import delete as sql_delete
    db.execute(
        sql_delete(CourseKnowledgePoint).where(CourseKnowledgePoint.material_id == material_id)
    )
    db.flush()

    # 2. 删除 Milvus 向量（通过 course_id 无法精确到单个 material，用 filter 表达式）
    from app.core.milvus import get_client
    try:
        client = get_client()
        if client.has_collection("course_chunks"):
            client.delete("course_chunks", filter=f'material_id == {material_id}')
    except Exception:
        pass

    # 3. 删除文件
    if material.file_path and os_mod.path.exists(material.file_path):
        os_mod.remove(material.file_path)

    # 4. 删除 MySQL chunk 记录
    db.execute(
        sql_delete(CourseMaterialChunk).where(CourseMaterialChunk.material_id == material_id)
    )

    # 5. 删除 material 记录
    db.delete(material)
    db.commit()


# ---- 知识点 ----


def list_knowledge_points(db: Session, course_id: int) -> list[dict]:
    """获取知识点树（按章节分组）。"""
    from app.models.knowledge_point import CourseKnowledgePoint

    rows = db.execute(
        select(CourseKnowledgePoint)
        .where(CourseKnowledgePoint.course_id == course_id)
        .order_by(CourseKnowledgePoint.order_index)
    ).scalars().all()

    # 按章节分组
    chapters: dict[str, list[dict]] = {}
    order_idx = 0
    for r in rows:
        ch = r.chapter_name or "未分类"
        if ch not in chapters:
            chapters[ch] = []
        chapters[ch].append({
            "id": r.id,
            "name": r.name,
            "category": r.category,
            "chapter_name": r.chapter_name,
            "order_index": r.order_index,
            "status": r.status,
        })

    return [
        {"chapter": ch, "points": pts}
        for ch, pts in chapters.items()
    ]


def get_knowledge_point(db: Session, point_id: int) -> dict | None:
    """获取知识点详情。"""
    from app.models.knowledge_point import CourseKnowledgePoint
    import json as json_mod

    kp = db.get(CourseKnowledgePoint, point_id)
    if not kp:
        return None

    material = db.get(CourseMaterial, kp.material_id)

    return {
        "id": kp.id,
        "name": kp.name,
        "category": kp.category,
        "chapter_name": kp.chapter_name,
        "summary": kp.summary,
        "key_concepts": json_mod.loads(kp.key_concepts) if kp.key_concepts else [],
        "prerequisites": json_mod.loads(kp.prerequisites) if kp.prerequisites else [],
        "page_range": kp.page_range,
        "order_index": kp.order_index,
        "material_name": material.file_name if material else "",
        "status": kp.status,
    }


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
