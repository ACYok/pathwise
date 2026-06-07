import io as io_mod
import logging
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

logger = logging.getLogger(__name__)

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
    logger.info(f"[process_material:{material_id}] Starting MinerU parse: {file_name}")
    final_text = _mineru_parse(file_path, file_name)

    # MinerU 失败则回退到 PyPDF2
    if not final_text:
        logger.warning(f"[process_material:{material_id}] MinerU failed, falling back to PyPDF2")
        try:
            final_text = _extract_pdf_text(file_path)
            logger.info(f"[process_material:{material_id}] PyPDF2 extracted {len(final_text)} chars")
        except Exception as e:
            logger.error(f"[process_material:{material_id}] PyPDF2 failed: {e}")
            final_text = ""

    if not final_text:
        material.status = "failed"
        db.commit()
        return

    # 提取章节树（S1）
    chapter_tree = _extract_chapter_tree(final_text)
    if chapter_tree:
        kb = db.get(CourseKnowledgeBase, material.knowledge_base_id)
        if kb:
            import json as _json
            kb.chapter_tree_json = _json.dumps(chapter_tree, ensure_ascii=False)
            db.commit()

    # 分块
    chunks = _split_chunks(final_text)
    if not chunks:
        material.status = "failed"
        db.commit()
        return

    # 标注 chunks 所属章节（S1）
    chunks = _tag_chunks_with_chapters(chunks, final_text, chapter_tree)

    # 向量化写 Milvus（分小批处理，避免大批量卡死）
    logger.info(f"[process_material:{material_id}] Embedding {len(chunks)} chunks (batch size=20)...")
    t0 = time.time()
    get_or_create_collection()

    EMBED_BATCH = 20
    all_embeddings: list[list[float]] = []
    chunk_texts = [c["content"] for c in chunks]
    for bi in range(0, len(chunk_texts), EMBED_BATCH):
        batch = chunk_texts[bi:bi + EMBED_BATCH]
        try:
            batch_embs = embed_texts(batch)
            all_embeddings.extend(batch_embs)
        except Exception as e:
            logger.error(f"[process_material:{material_id}] Embed batch {bi//EMBED_BATCH} failed: {e}")
            material.status = "failed"
            db.commit()
            return
        if bi % 100 == 0 or bi + EMBED_BATCH >= len(chunk_texts):
            logger.info(f"[process_material:{material_id}] Embedded {min(bi+EMBED_BATCH, len(chunk_texts))}/{len(chunk_texts)} chunks ({time.time()-t0:.0f}s)")

    logger.info(f"[process_material:{material_id}] All embeddings done in {time.time()-t0:.1f}s")

    chunk_ids = [f"chunk_{material.id}_{c['index']}" for c in chunks]
    page_ranges = [c.get("page_range", "") or "" for c in chunks]
    token_counts = [c.get("token_count", 0) for c in chunks]

    add_chunks(
        course_id=material.course_id,
        material_id=material.id,
        chunk_texts=chunk_texts,
        embeddings=all_embeddings,
        vector_ids=chunk_ids,
        page_ranges=page_ranges,
        token_counts=token_counts,
    )
    logger.info(f"[process_material:{material_id}] Milvus done, writing MySQL...")

    # 写入 MySQL
    for i, c in enumerate(chunks):
        db.add(CourseMaterialChunk(
            material_id=material.id,
            chunk_index=c["index"],
            content=c["content"],
            page_range=c.get("page_range"),
            token_count=c.get("token_count", 0),
            vector_id=chunk_ids[i],
            chapter_name=c.get("chapter_name"),
        ))

    material.status = "completed"
    kb = db.get(CourseKnowledgeBase, material.knowledge_base_id)
    if kb:
        kb.status = "ready"
    db.commit()
    logger.info(f"[process_material:{material_id}] Status→completed, spawning KP extraction thread")

    # 后台提取结构化知识点（独立线程，不阻塞主流程）
    import threading as _threading
    _threading.Thread(
        target=_extract_knowledge_points,
        args=(material_id, material.course_id),
        daemon=True,
    ).start()


def _extract_knowledge_points(material_id: int, course_id: int):
    """从教材 chunks 中 LLM 提取结构化知识点（S2 重构：按章节分批，并行调用）。"""
    import asyncio as _asyncio
    import json as _json
    from app.core.database import SessionLocal
    from app.models.knowledge_point import CourseKnowledgePoint
    from app.services.llm import chat as llm_chat

    db = SessionLocal()
    try:
        material = db.get(CourseMaterial, material_id)
        if not material:
            return

        # 获取所有 chunks（已按章节标注）
        chunks = db.execute(
            select(CourseMaterialChunk)
            .where(CourseMaterialChunk.material_id == material_id)
            .order_by(CourseMaterialChunk.chunk_index)
        ).scalars().all()

        if not chunks:
            return

        # 按章节分组 chunks
        chapter_chunks: dict[str, list[CourseMaterialChunk]] = {}
        for c in chunks:
            ch_name = c.chapter_name or "未分类"
            if ch_name not in chapter_chunks:
                chapter_chunks[ch_name] = []
            chapter_chunks[ch_name].append(c)

        # 从 CourseKnowledgeBase 获取章节 order
        kb = db.get(CourseKnowledgeBase, material.knowledge_base_id)
        chapter_order_map: dict[str, int] = {}
        if kb and kb.chapter_tree_json:
            try:
                tree = _json.loads(kb.chapter_tree_json)
                for item in tree:
                    if item["level"] == 1:
                        chapter_order_map[item["title"]] = item.get("order", 0)
            except (_json.JSONDecodeError, KeyError):
                pass

        # 每个章节的提取任务
        async def extract_chapter(chapter_name: str, ch_chunks: list) -> tuple[str, list[dict]]:
            combined = "\n\n".join([c.content for c in ch_chunks])[:12000]
            if not combined.strip():
                return chapter_name, []
            prompt = _KP_EXTRACTION_PER_CHAPTER_PROMPT.format(
                chapter_name=chapter_name, text=combined,
            )
            try:
                response_text = await llm_chat(
                    [{"role": "user", "content": prompt}],
                    temperature=0.2,
                )
                result = _json.loads(response_text)
                points = result.get("points", []) if isinstance(result, dict) else []
                if isinstance(result, list):
                    points = result
                return chapter_name, points
            except Exception:
                return chapter_name, []

        # 按章节顺序排序后并行调用 LLM
        sorted_chapters = sorted(
            chapter_chunks.items(),
            key=lambda x: chapter_order_map.get(x[0], 999),
        )

        async def parallel_extract():
            tasks = [
                extract_chapter(ch_name, ch_chunks)
                for ch_name, ch_chunks in sorted_chapters
            ]
            return await _asyncio.gather(*tasks)

        results = _asyncio.run(parallel_extract())

        # 按章节顺序写入知识点
        global_order = 0
        for chapter_name, points in results:
            for kp in points:
                _save_knowledge_point(
                    db, course_id, material_id, kp,
                    global_order, chapter_name,
                )
                global_order += 1
    finally:
        db.close()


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


_KP_EXTRACTION_PER_CHAPTER_PROMPT = """你是一个课程知识库解析器。从以下教材文本中提取结构化知识点。

当前章节：{chapter_name}

教材文本：
{text}

请严格输出 JSON 格式（不要 markdown 代码块），结构如下：
{{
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

规则：
- 所有知识点均属于当前章节「{chapter_name}」
- category 从 concept(概念)、technique(技术)、algorithm(算法)、theory(理论)、tool(工具) 中选择
- 提取 3-8 个知识点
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
        "neo4j_node_id": kp.neo4j_node_id,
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
        logger.warning("MinerU token not configured")
        return None

    try:
        base = settings.mineru_base_url
        headers = {"Authorization": f"Bearer {token}"}
        file_size = os.path.getsize(file_path)
        logger.info(f"MinerU: file={file_name}, size={file_size}")

        # 1. 获取预签名上传 URL
        resp = requests.post(
            f"{base}/api/v4/file-urls/batch",
            json={"files": [{"name": file_name, "size": file_size}]},
            headers={**headers, "Content-Type": "application/json"},
            timeout=30,
        )
        if resp.status_code != 200:
            logger.error(f"MinerU step1 failed: HTTP {resp.status_code}, body={resp.text[:200]}")
            return None
        data = resp.json()
        if data.get("code") != 0:
            logger.error(f"MinerU step1 code != 0: {data}")
            return None
        upload_url = data["data"]["file_urls"][0]
        batch_id = data["data"]["batch_id"]
        logger.info(f"MinerU step1 ok, batch_id={batch_id}")

        # 2. PUT 上传文件
        with open(file_path, "rb") as f:
            put_resp = requests.put(upload_url, data=f, timeout=120)
        if put_resp.status_code not in (200, 204):
            logger.error(f"MinerU step2 upload failed: HTTP {put_resp.status_code}")
            return None
        logger.info(f"MinerU step2 upload ok")

        # 3. 轮询结果（最多等 120s）
        for attempt in range(24):
            time.sleep(5)
            poll_resp = requests.get(
                f"{base}/api/v4/extract-results/batch/{batch_id}",
                headers=headers,
                timeout=10,
            )
            if poll_resp.status_code != 200:
                logger.warning(f"MinerU poll attempt {attempt+1}: HTTP {poll_resp.status_code}")
                continue
            poll_data = poll_resp.json()
            if poll_data.get("code") != 0:
                logger.warning(f"MinerU poll attempt {attempt+1}: code != 0")
                continue
            results = poll_data.get("data", {}).get("extract_result", [])
            if not results:
                continue
            state = results[0].get("state", "")
            logger.info(f"MinerU poll {attempt+1}: state={state}")
            if state == "done":
                zip_url = results[0].get("full_zip_url", "")
                if zip_url:
                    zip_resp = requests.get(zip_url, timeout=60)
                    if zip_resp.status_code == 200:
                        with zipfile.ZipFile(io_mod.BytesIO(zip_resp.content)) as zf:
                            for name in zf.namelist():
                                if name.endswith(".md"):
                                    text = zf.read(name).decode("utf-8", errors="replace")
                                    logger.info(f"MinerU done: {len(text)} chars from {name}")
                                    return text
                break
            elif state == "failed":
                logger.error(f"MinerU processing failed for batch {batch_id}")
                break

    except Exception as e:
        logger.error(f"MinerU exception: {e}", exc_info=True)
    return None


def _split_chunks(text: str, max_chars: int = 500) -> list[dict]:
    """按段落 + 长度做语义分块，返回每个 chunk 及其在原文中的起始位置。"""
    paragraphs = re.split(r"\n\s*\n", text)
    chunks = []
    buf = ""
    buf_start = 0
    idx = 0
    pos = 0  # 当前在原文中的字符位置
    for para in paragraphs:
        para = para.strip()
        para_len = len(para)
        if not para:
            pos += para_len + 2  # 跳过空段的分隔符
            continue
        if len(buf) + len(para) > max_chars and buf:
            chunks.append({
                "index": idx, "content": buf, "token_count": len(buf),
                "start_pos": buf_start,
            })
            idx += 1
            buf_start = pos
            buf = para
        else:
            if not buf:
                buf_start = pos
            buf = (buf + "\n\n" + para).strip()
        pos += para_len + 2  # 段间分隔符 \n\n
    if buf:
        chunks.append({
            "index": idx, "content": buf, "token_count": len(buf),
            "start_pos": buf_start,
        })
    return chunks


def _highlight(text: str, query: str) -> str:
    for word in query.split():
        text = re.sub(f"({re.escape(word)})", r"**\1**", text, flags=re.IGNORECASE)
    return text[:500]


# ---- 章节提取 (S1) ----


def _extract_chapter_tree(md_text: str) -> list[dict]:
    """从 MinerU 产出的 Markdown 中提取章节标题树。

    解析 # (一级) 和 ## (二级) 标题行，排除代码块内的行。
    返回 [{title, level, position, order}, ...]
    """
    chapters: list[dict] = []
    in_code_block = False
    order = 0

    for i, line in enumerate(md_text.split("\n")):
        stripped = line.strip()

        # 检测代码块边界
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        # 匹配标题行
        h1 = re.match(r"^#\s+(.+)$", stripped)
        h2 = re.match(r"^##\s+(.+)$", stripped)

        if h1:
            title = h1.group(1).strip()
            # 跳过太短或明显不是章节标题的行（如 "简介"）
            if len(title) >= 2:
                chapters.append({
                    "title": title,
                    "level": 1,
                    "position": i,  # 行号定位
                    "order": order,
                })
                order += 1
        elif h2:
            title = h2.group(1).strip()
            if len(title) >= 2:
                # 找到最近的上级一级标题
                parent = ""
                for c in reversed(chapters):
                    if c["level"] == 1:
                        parent = c["title"]
                        break
                chapters.append({
                    "title": title,
                    "level": 2,
                    "parent": parent,
                    "position": i,
                    "order": order,
                })
                order += 1

    return chapters


def _tag_chunks_with_chapters(
    chunks: list[dict],
    md_text: str,
    chapter_tree: list[dict],
) -> list[dict]:
    """根据 chunk 在原文中的位置，标注每个 chunk 所属章节。

    策略：以一级标题为章节边界，chunk 的 start_pos 落在哪个边界内就属于哪个章节。
    二级标题只作为参考信息，不作为独立章节边界。
    """
    if not chapter_tree:
        for c in chunks:
            c["chapter_name"] = None
        return chunks

    # 仅取一级标题作为章节边界
    h1_chapters = [ch for ch in chapter_tree if ch["level"] == 1]

    if not h1_chapters:
        for c in chunks:
            c["chapter_name"] = None
        return chunks

    # 计算每个一级标题在原文中的字符位置（通过行号映射）
    lines = md_text.split("\n")
    # 构建行号 → 字符位置的映射
    line_positions: list[int] = []
    char_pos = 0
    for line in lines:
        line_positions.append(char_pos)
        char_pos += len(line) + 1  # +1 for \n

    for chunk in chunks:
        chunk_start = chunk.get("start_pos", 0)
        chunk["chapter_name"] = None

        # 找到 chunk 起始位置之后的最近标题
        for i in range(len(h1_chapters) - 1, -1, -1):
            ch = h1_chapters[i]
            ch_line = ch["position"]
            if ch_line < len(line_positions):
                ch_char_pos = line_positions[ch_line]
                if chunk_start >= ch_char_pos:
                    chunk["chapter_name"] = ch["title"]
                    break

    return chunks
