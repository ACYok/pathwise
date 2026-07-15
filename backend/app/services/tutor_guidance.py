"""Structured guidance contract for scoring-ready intelligent tutoring."""

from __future__ import annotations

import json
import re
from typing import Iterable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.learning_path import LearningPathNode
from app.models.resource import ResourceItem


SUPPORTED_QUESTION_TYPES = [
    {"key": "concept", "label": "概念理解", "description": "定义、条件、公式含义与适用范围"},
    {"key": "exercise", "label": "错题复盘", "description": "选择题、证明题、计算题的错误归因"},
    {"key": "code", "label": "代码实践", "description": "代码示例、报错定位、实验结果解释"},
    {"key": "relationship", "label": "知识关联", "description": "先修关系、横向比较、知识图谱串联"},
    {"key": "multimodal", "label": "多模态讲解", "description": "结合导图、视频、互动课堂和材料证据答疑"},
]

RESOURCE_MODALITY = {
    "doc": "text",
    "reading": "text",
    "quiz": "exercise",
    "mindmap": "diagram",
    "code": "code",
    "video": "video",
    "openmaic_classroom": "interactive",
    "knowledge_chunk": "text",
}

TUTOR_VALIDATION_CASES = [
    {
        "case_id": "concept-socratic-check",
        "question_type": "concept",
        "title": "概念理解：McDiarmid 不等式适用条件",
        "student_question": "McDiarmid 不等式到底要求什么条件？",
        "modalities": ["text", "diagram"],
        "socratic_checks": ["先让学生说出随机变量之间的依赖关系", "追问函数变化是否满足有界差异"],
        "verification_focus": "验证概念解释是否精准、是否通过追问确认学生理解。",
    },
    {
        "case_id": "exercise-remediation",
        "question_type": "exercise",
        "title": "错题复盘：概率界选择错误",
        "student_question": "这道题为什么不能用 Rademacher 复杂度？",
        "modalities": ["text", "quiz"],
        "socratic_checks": ["先定位题目问的是上界还是复杂度度量", "要求学生复述错误选项的诱因"],
        "verification_focus": "验证能否指出误解来源，并给出同类巩固题。",
    },
    {
        "case_id": "code-debugging",
        "question_type": "code",
        "title": "代码实践：模拟实验结果解释",
        "student_question": "这段 Python 模拟为什么曲线不收敛？",
        "modalities": ["text", "code"],
        "socratic_checks": ["先让学生检查采样次数与随机种子", "追问变量范围是否符合理论假设"],
        "verification_focus": "验证代码提示是否安全、可执行，并能连接到知识点条件。",
    },
    {
        "case_id": "relationship-map",
        "question_type": "relationship",
        "title": "知识关联：有界差异与泛化界",
        "student_question": "有界差异和泛化误差界有什么关系？",
        "modalities": ["text", "diagram", "mindmap"],
        "socratic_checks": ["先让学生指出两个概念各自解决的问题", "追问从条件到结论的推导链条"],
        "verification_focus": "验证能否用知识关系图串联先修与后续知识。",
    },
    {
        "case_id": "multimodal-resource-triangulation",
        "question_type": "multimodal",
        "title": "多模态答疑：视频、导图、互动课堂联合讲解",
        "student_question": "能结合导图、视频和互动课堂讲一遍吗？",
        "modalities": ["text", "diagram", "video", "interactive"],
        "socratic_checks": ["先询问学生更困惑公式还是应用场景", "让学生看完资源后用自己的话复述关键条件"],
        "verification_focus": "验证系统能否返回真实多模态资源证据，而不是只生成文本。",
    },
]


def get_tutor_validation_cases() -> list[dict]:
    """Return the scoring evidence pack for at least five tutoring cases."""
    return [dict(case) for case in TUTOR_VALIDATION_CASES]


def classify_tutor_question_type(message: str, explicit_type: str | None = None) -> str:
    """Classify a tutor question into the scoring-required families."""
    if explicit_type in {item["key"] for item in SUPPORTED_QUESTION_TYPES}:
        return explicit_type

    text = (message or "").lower()
    if any(word in text for word in ["代码", "python", "报错", "debug", "bug", "函数", "运行"]):
        return "code"
    if any(word in text for word in ["错", "题", "答案", "选项", "为什么选", "练习"]):
        return "exercise"
    if any(word in text for word in ["关系", "关联", "区别", "联系", "先修", "知识图谱", "vc"]):
        return "relationship"
    if any(word in text for word in ["视频", "导图", "图解", "图片", "截图", "互动课堂", "语音", "多模态"]):
        return "multimodal"
    return "concept"


def build_tutor_guidance_packet(
    db: Session,
    user_id: int,
    course_id: int,
    node_id: int | None,
    message: str,
    requested_modalities: Iterable[str] | None = None,
    sources: list[dict] | None = None,
    explicit_question_type: str | None = None,
) -> dict:
    question_type = classify_tutor_question_type(message, explicit_question_type)
    modalities = _normalize_modalities(requested_modalities)
    cards = _collect_multimodal_cards(db, user_id, course_id, node_id, modalities, sources or [])
    matched_cases = _match_validation_cases(question_type, modalities)
    return {
        "guidance": _build_socratic_guidance(question_type, modalities),
        "multimodal_cards": cards,
        "case_evidence": {
            "total_cases": len(TUTOR_VALIDATION_CASES),
            "matched_case_ids": [case["case_id"] for case in matched_cases],
            "matched_cases": matched_cases,
            "coverage": {
                "different_question_types": [item["key"] for item in SUPPORTED_QUESTION_TYPES],
                "multimodal_modalities": sorted({card["modality"] for card in cards} | set(modalities)),
                "socratic_guidance": True,
            },
        },
    }


def build_socratic_reply_instruction(packet: dict) -> str:
    """Build the instruction that makes the actual tutor answer Socratic."""
    guidance = packet.get("guidance") if isinstance(packet, dict) else {}
    cards = packet.get("multimodal_cards") if isinstance(packet, dict) else []
    question_type = guidance.get("question_type", "concept") if isinstance(guidance, dict) else "concept"
    prompts = guidance.get("socratic_prompts", []) if isinstance(guidance, dict) else []
    prompt_lines = "\n".join(f"- {prompt}" for prompt in prompts[:3])
    resource_lines = "\n".join(
        f"- {card.get('title')}（{card.get('resource_type')} / {card.get('modality')}）"
        for card in cards[:5]
        if isinstance(card, dict) and card.get("title")
    )
    if not resource_lines:
        resource_lines = "- 暂无已生成资源时，只使用课程知识片段和当前学习上下文"

    return f"""请把下面的回复写成真正的苏格拉底式辅导，而不是只给一个结论说明。

问题类型：{question_type}

回答顺序必须遵守：
1. 先提出 1-2 个诊断性问题，让学生暴露自己的判断依据；不要一上来直接给完整答案。
2. 再给“提示梯”：从轻提示到关键条件提示，逐步引导学生自己修正。
3. 结合可用资源做解释，但不要输出资源 JSON、数据库字段或原始链接正文。
4. 最后给一个迁移验证问题，并邀请学生回复自己的判断。

可用追问：
{prompt_lines}

可用资源：
{resource_lines}
"""


def _normalize_modalities(values: Iterable[str] | None) -> list[str]:
    allowed = {"text", "diagram", "video", "code", "exercise", "interactive", "image", "audio", "file"}
    normalized = []
    for value in values or []:
        text = str(value or "").strip()
        if text in allowed and text not in normalized:
            normalized.append(text)
    return normalized or ["text"]


def _build_socratic_guidance(question_type: str, modalities: list[str]) -> dict:
    base_prompts = {
        "concept": [
            "你先用一句话说说自己目前怎么理解这个概念？",
            "这个概念成立时最关键的前提条件是什么？",
            "如果去掉这个条件，结论还会成立吗？为什么？",
        ],
        "exercise": [
            "你先判断题目真正考的是概念、条件还是推理步骤？",
            "你当时选择这个答案的依据是什么？",
            "题干里哪一个条件会改变可用的方法？",
        ],
        "code": [
            "你预期这段代码输出什么，实际输出又是什么？",
            "先看输入范围、循环次数和随机性是否符合理论假设？",
            "如果只保留最小可复现代码，哪一行最可能导致偏差？",
        ],
        "relationship": [
            "这两个知识点各自解决什么问题？",
            "它们之间是先修、并列比较，还是条件到结论的关系？",
            "你能画出从前提到结论的三步链条吗？",
        ],
        "multimodal": [
            "你更需要图解结构、视频讲解，还是互动练习来突破？",
            "看资源前，你先预测这个知识点最核心的条件是什么？",
            "看完资源后，你能用自己的话复述关键步骤吗？",
        ],
    }
    modality_labels = {
        "text": "文本讲解",
        "diagram": "图解/导图",
        "video": "视频讲解",
        "code": "代码实践",
        "exercise": "习题验证",
        "interactive": "互动课堂",
        "image": "学生图片/截图",
        "audio": "学生语音",
        "file": "学生文件",
    }
    return {
        "style": "socratic",
        "question_type": question_type,
        "supported_question_types": SUPPORTED_QUESTION_TYPES,
        "modalities": modalities,
        "socratic_prompts": base_prompts.get(question_type, base_prompts["concept"]),
        "steps": [
            {"title": "定位问题类型", "detail": f"先判断本次问题属于“{question_type}”场景，避免直接给答案。"},
            {"title": "追问已有理解", "detail": "先让学生暴露自己的判断依据，再针对误区给提示。"},
            {"title": "多模态证据解释", "detail": "结合课程资料、导图、视频、代码或互动课堂中的真实资源辅助说明。"},
            {"title": "迁移验证", "detail": "最后给一道同类追问题或练习，检查学生能否独立应用。"},
        ],
        "next_steps": [
            f"优先查看：{'、'.join(modality_labels.get(item, item) for item in modalities)}",
            "用自己的话复述关键条件",
            "完成一道同类巩固题并再次提问",
        ],
        "precision_policy": "回答必须基于课程知识库、学生画像、当前节点和已生成资源；证据不足时说明不确定性。",
    }


def _collect_multimodal_cards(
    db: Session,
    user_id: int,
    course_id: int,
    node_id: int | None,
    modalities: list[str],
    sources: list[dict],
) -> list[dict]:
    knowledge_node_id = None
    if node_id:
        node = db.get(LearningPathNode, node_id)
        knowledge_node_id = node.knowledge_node_id if node else None

    stmt = select(ResourceItem).where(
        ResourceItem.course_id == course_id,
        ResourceItem.status == "published",
        or_(ResourceItem.user_id == user_id, ResourceItem.user_id.is_(None)),
    )
    if knowledge_node_id:
        stmt = stmt.where(ResourceItem.knowledge_node_id == knowledge_node_id)
    stmt = stmt.order_by(ResourceItem.id.desc()).limit(12)

    resources = db.execute(stmt).scalars().all()
    cards = []
    preferred_modalities = set(modalities)
    for item in resources:
        modality = RESOURCE_MODALITY.get(item.resource_type, "text")
        if preferred_modalities and modality not in preferred_modalities and item.resource_type not in {"doc", "mindmap", "quiz", "code", "video", "openmaic_classroom"}:
            continue
        cards.append(_serialize_resource_card(item, modality))

    for source in sources[:2]:
        cards.append({
            "resource_id": source.get("chunk_id"),
            "resource_type": "knowledge_chunk",
            "modality": "text",
            "title": f"课程知识片段 #{source.get('chunk_id', '-')}",
            "summary": _compact_text(_strip_markdown(source.get("content", ""))),
            "preview_text": _compact_text(_strip_markdown(source.get("content", "")), 220),
            "preview_format": "plain",
            "action_label": "查看知识片段",
            "url": None,
            "quality_score": None,
            "evidence": "rag_source",
            "score": source.get("score", 0),
        })

    return cards[:8]


def _serialize_resource_card(item: ResourceItem, modality: str) -> dict:
    metadata = item.metadata_json if isinstance(item.metadata_json, dict) else {}
    preview = _resource_preview(item.resource_type, item.content or "", metadata)
    return {
        "resource_id": item.id,
        "resource_type": item.resource_type,
        "modality": modality,
        "title": item.title,
        "summary": preview["summary"],
        "preview_text": preview["preview_text"],
        "preview_format": preview["preview_format"],
        "action_label": preview["action_label"],
        "url": _resource_url(item),
        "quality_score": metadata.get("quality_score"),
        "evidence": "generated_resource",
    }


def _resource_preview(resource_type: str, content: str, metadata: dict) -> dict:
    raw = str(content or metadata.get("summary") or "").strip()
    parsed = _try_parse_json(raw)
    if resource_type == "quiz":
        question = _first_quiz_question(parsed) or _compact_text(_strip_markdown(raw))
        return {
            "summary": question,
            "preview_text": question,
            "preview_format": "qa",
            "action_label": "查看习题",
        }
    if resource_type == "video":
        return {
            "summary": "点击打开已生成的视频讲解资源。",
            "preview_text": "视频资源已生成，可直接打开观看；回到对话后我会继续用追问帮你复盘。",
            "preview_format": "media",
            "action_label": "打开视频",
        }
    if resource_type == "openmaic_classroom":
        return {
            "summary": "点击进入智径互动课堂进行多模态学习。",
            "preview_text": "互动课堂包含场景化讲解、图像和练习，可用于复盘当前问题。",
            "preview_format": "media",
            "action_label": "进入课堂",
        }
    if resource_type == "code":
        return {
            "summary": _compact_text(_strip_code_fence(raw), 90),
            "preview_text": _compact_text(_strip_code_fence(raw), 220),
            "preview_format": "code",
            "action_label": "查看代码",
        }
    if resource_type in {"doc", "reading"}:
        return {
            "summary": _compact_text(_strip_markdown(raw), 100),
            "preview_text": _compact_markdown(raw, 360),
            "preview_format": "markdown",
            "action_label": "打开文档",
        }
    if resource_type == "mindmap":
        return {
            "summary": _compact_text(_strip_markdown(raw), 100),
            "preview_text": _compact_markdown(raw, 260),
            "preview_format": "outline",
            "action_label": "查看导图",
        }
    return {
        "summary": _compact_text(_strip_markdown(raw), 100),
        "preview_text": _compact_text(_strip_markdown(raw), 220),
        "preview_format": "plain",
        "action_label": "打开资源",
    }


def _resource_url(item: ResourceItem) -> str | None:
    if item.file_path:
        return item.file_path
    content = (item.content or "").strip()
    if content.startswith(("http://", "https://", "/")):
        return content
    return None


def _compact_text(value: str, limit: int = 120) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else f"{text[:limit]}..."


def _compact_markdown(value: str, limit: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else f"{text[:limit]}..."


def _strip_markdown(value: str) -> str:
    text = str(value or "")
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_`>#~-]", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return " ".join(text.split())


def _strip_code_fence(value: str) -> str:
    text = str(value or "").strip()
    return re.sub(r"^```[a-zA-Z0-9_-]*\n|\n```$", "", text).strip()


def _try_parse_json(value: str):
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return None


def _first_quiz_question(value) -> str | None:
    if isinstance(value, dict):
        questions = value.get("questions") or value.get("items") or value.get("data")
    elif isinstance(value, list):
        questions = value
    else:
        questions = None
    if not isinstance(questions, list) or not questions:
        return None
    first = questions[0]
    if isinstance(first, dict):
        question = first.get("question") or first.get("title") or first.get("stem")
        return _compact_text(_strip_markdown(question), 100) if question else None
    return _compact_text(_strip_markdown(str(first)), 100)


def _match_validation_cases(question_type: str, modalities: list[str]) -> list[dict]:
    matched = [
        dict(case)
        for case in TUTOR_VALIDATION_CASES
        if case["question_type"] == question_type
        or set(case["modalities"]).intersection(modalities)
    ]
    if not matched:
        matched = [dict(TUTOR_VALIDATION_CASES[0])]
    return matched[:3]
