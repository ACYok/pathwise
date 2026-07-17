import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import tutor_multimodal
from app.api.tutor import router as tutor_router


def test_enrich_tutor_attachments_adds_vision_summary_when_configured(monkeypatch):
    async def fake_describe(attachment):
        assert attachment["image_data_url"].startswith("data:image/png;base64,")
        return "图片中是一道关于梯度下降损失震荡的题目。"

    monkeypatch.setattr(tutor_multimodal.settings, "tutor_vision_api_key", "test-key")
    monkeypatch.setattr(tutor_multimodal, "_describe_image_attachment", fake_describe)

    result = asyncio.run(tutor_multimodal.enrich_tutor_attachments_with_vision([
        {
            "name": "question.png",
            "mime_type": "image/png",
            "modality": "image",
            "image_data_url": "data:image/png;base64,aW1hZ2U=",
        }
    ]))

    assert result[0]["vision_summary"] == "图片中是一道关于梯度下降损失震荡的题目。"


def test_enrich_tutor_attachments_skips_images_without_key(monkeypatch):
    monkeypatch.setattr(tutor_multimodal.settings, "tutor_vision_api_key", "")

    result = asyncio.run(tutor_multimodal.enrich_tutor_attachments_with_vision([
        {
            "name": "question.png",
            "mime_type": "image/png",
            "modality": "image",
            "image_data_url": "data:image/png;base64,aW1hZ2U=",
        }
    ]))

    assert "vision_summary" not in result[0]


def test_tutor_router_exposes_image_generation_endpoint():
    paths = {route.path for route in tutor_router.routes}

    assert "/api/tutor/image" in paths
