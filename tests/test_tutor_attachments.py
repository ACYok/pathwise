import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.tutor_attachments import build_tutor_attachment_context, normalize_tutor_attachments


def test_normalize_tutor_attachments_extracts_modalities_and_text_context():
    attachments = normalize_tutor_attachments([
        {
            "name": "error-screenshot.png",
            "mime_type": "image/png",
            "size": 12345,
            "description": "截图里显示梯度下降曲线发散",
        },
        {
            "name": "student-code.py",
            "mime_type": "text/x-python",
            "size": 52,
            "content_text": "for i in range(10):\n    print(loss[i])",
        },
    ])

    assert [item["modality"] for item in attachments] == ["image", "code"]
    context = build_tutor_attachment_context(attachments)
    assert "学生上传附件" in context
    assert "error-screenshot.png" in context
    assert "梯度下降曲线发散" in context
    assert "student-code.py" in context
    assert "print(loss[i])" in context


def test_normalize_tutor_attachments_limits_count_and_text_size():
    attachments = normalize_tutor_attachments([
        {"name": f"file-{idx}.txt", "mime_type": "text/plain", "content_text": "x" * 9000}
        for idx in range(6)
    ])

    assert len(attachments) == 4
    assert len(attachments[0]["content_text"]) <= 4003


def test_normalize_tutor_attachments_preserves_safe_image_data_url_and_vision_summary():
    attachments = normalize_tutor_attachments([
        {
            "name": "question.png",
            "mime_type": "image/png",
            "image_data_url": "data:image/png;base64,aW1hZ2U=",
            "vision_summary": "图中展示了一道梯度下降损失曲线题。",
        }
    ])

    assert attachments[0]["modality"] == "image"
    assert attachments[0]["image_data_url"] == "data:image/png;base64,aW1hZ2U="
    context = build_tutor_attachment_context(attachments)
    assert "图像识别" in context
    assert "梯度下降损失曲线" in context
