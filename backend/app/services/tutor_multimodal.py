"""Multimodal helpers for intelligent tutoring."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

VISION_SUMMARY_LIMIT = 1200


async def enrich_tutor_attachments_with_vision(
    attachments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Add image recognition summaries to image attachments when configured."""
    enriched = [dict(item) for item in attachments]
    if not settings.tutor_vision_api_key:
        return enriched

    for item in enriched:
        if item.get("modality") != "image" or not item.get("image_data_url") or item.get("vision_summary"):
            continue
        try:
            summary = await _describe_image_attachment(item)
        except Exception as exc:  # pragma: no cover - defensive logging path
            logger.warning("Tutor image recognition failed for %s: %s", item.get("name"), exc)
            continue
        if summary:
            item["vision_summary"] = _trim_summary(summary)
    return enriched


async def _describe_image_attachment(attachment: dict[str, Any]) -> str:
    client = AsyncOpenAI(
        api_key=settings.tutor_vision_api_key,
        base_url=settings.tutor_vision_base_url,
        timeout=settings.tutor_vision_timeout_seconds,
    )
    response = await client.chat.completions.create(
        model=settings.tutor_vision_model,
        temperature=0.1,
        max_tokens=800,
        messages=[
            {
                "role": "system",
                "content": (
                    "你是机器学习课程智能辅导的图文识别工具。"
                    "请识别图片中的题目、公式、图表、报错或学习材料，"
                    "输出可供导师引用的中文摘要；不确定的内容要明确说明。"
                ),
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"附件名：{attachment.get('name', 'image')}\n"
                            "请提取图片中的关键信息，并指出它和学生问题可能相关的点。"
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": str(attachment["image_data_url"])},
                    },
                ],
            },
        ],
    )
    return response.choices[0].message.content or ""


async def generate_tutor_image(
    prompt: str,
    *,
    width: int = 1024,
    height: int = 576,
) -> dict[str, Any]:
    """Generate an image for tutor explanations using the configured Qwen Image provider."""
    if not settings.tutor_image_api_key:
        raise ValueError("TUTOR_IMAGE_API_KEY is not configured")

    base_url = settings.tutor_image_base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=settings.tutor_image_timeout_seconds) as client:
        response = await client.post(
            f"{base_url}/api/v1/services/aigc/multimodal-generation/generation",
            headers={
                "Authorization": f"Bearer {settings.tutor_image_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.tutor_image_model,
                "input": {
                    "messages": [
                        {
                            "role": "user",
                            "content": [{"text": prompt}],
                        }
                    ]
                },
                "parameters": {
                    "prompt_extend": True,
                    "watermark": False,
                    "size": f"{width}*{height}",
                },
            },
        )
    response.raise_for_status()
    data = response.json()
    content = data.get("output", {}).get("choices", [{}])[0].get("message", {}).get("content", [])
    image_url = next((item.get("image") for item in content if item.get("image")), None)
    if not image_url:
        raise ValueError("Qwen Image response did not include an image URL")
    return {"url": image_url, "width": width, "height": height, "model": settings.tutor_image_model}


def _trim_summary(value: str) -> str:
    text = value.replace("\x00", "").strip()
    return text if len(text) <= VISION_SUMMARY_LIMIT else f"{text[:VISION_SUMMARY_LIMIT]}..."
