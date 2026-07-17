"""Normalize student-uploaded multimodal tutoring attachments."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

MAX_ATTACHMENTS = 4
MAX_ATTACHMENT_TEXT = 4000
MAX_IMAGE_DATA_URL = 3_000_000

CODE_EXTENSIONS = {".py", ".js", ".ts", ".tsx", ".vue", ".java", ".cpp", ".c", ".sql", ".ipynb"}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".yaml", ".yml", ".log"}


def normalize_tutor_attachments(values: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Return a compact, prompt-safe attachment list."""
    normalized: list[dict[str, Any]] = []
    for raw in values or []:
        if not isinstance(raw, dict) or len(normalized) >= MAX_ATTACHMENTS:
            break
        name = _clean_text(raw.get("name"), 120) or "未命名附件"
        mime_type = _clean_text(raw.get("mime_type") or raw.get("mimeType"), 100)
        modality = _infer_modality(name, mime_type, raw.get("modality"))
        item = {
            "name": name,
            "mime_type": mime_type or "application/octet-stream",
            "modality": modality,
            "size": _coerce_size(raw.get("size")),
        }
        content_text = _clean_text(raw.get("content_text") or raw.get("contentText"), MAX_ATTACHMENT_TEXT)
        if content_text and modality in {"file", "code"}:
            item["content_text"] = content_text
        image_data_url = _clean_image_data_url(raw.get("image_data_url") or raw.get("imageDataUrl"))
        if image_data_url and modality == "image":
            item["image_data_url"] = image_data_url
        vision_summary = _clean_text(raw.get("vision_summary") or raw.get("visionSummary"), 1200)
        if vision_summary and modality == "image":
            item["vision_summary"] = vision_summary
        description = _clean_text(raw.get("description"), 800)
        if description:
            item["description"] = description
        normalized.append(item)
    return normalized


def build_tutor_attachment_context(attachments: list[dict[str, Any]]) -> str:
    """Build a readable context block for the tutor prompt."""
    if not attachments:
        return ""

    lines = ["## 学生上传附件"]
    for index, item in enumerate(attachments, start=1):
        size_text = f"{item.get('size')} bytes" if item.get("size") else "未知大小"
        lines.append(
            f"{index}. {item.get('name')}（{item.get('modality')} / {item.get('mime_type')} / {size_text}）"
        )
        if item.get("description"):
            lines.append(f"   学生描述：{item['description']}")
        if item.get("vision_summary"):
            lines.append(f"   图像识别：{item['vision_summary']}")
        if item.get("content_text"):
            lines.append("   可读内容：")
            for content_line in str(item["content_text"]).splitlines()[:80]:
                lines.append(f"   {content_line}")
    return "\n".join(lines)


def attachment_modalities(attachments: list[dict[str, Any]]) -> list[str]:
    result: list[str] = []
    for item in attachments:
        modality = str(item.get("modality") or "").strip()
        if modality and modality not in result:
            result.append(modality)
    return result


def _infer_modality(name: str, mime_type: str, explicit: Any) -> str:
    explicit_text = str(explicit or "").strip()
    if explicit_text in {"image", "audio", "video", "file", "code"}:
        return explicit_text
    suffix = Path(name).suffix.lower()
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("audio/"):
        return "audio"
    if mime_type.startswith("video/"):
        return "video"
    if suffix in CODE_EXTENSIONS:
        return "code"
    return "file"


def _clean_text(value: Any, limit: int) -> str:
    text = str(value or "").replace("\x00", "").strip()
    return text if len(text) <= limit else f"{text[:limit]}..."


def _clean_image_data_url(value: Any) -> str:
    text = str(value or "").replace("\x00", "").strip()
    if not text or len(text) > MAX_IMAGE_DATA_URL:
        return ""
    if not re.match(r"^data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=_-]+$", text):
        return ""
    return text


def _coerce_size(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None
