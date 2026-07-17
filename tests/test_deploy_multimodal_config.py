from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_prod_compose_passes_openmaic_qwen_tts_and_tutor_multimodal_env():
    compose = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))

    backend_env = compose["services"]["backend"]["environment"]
    assert "TUTOR_VISION_API_KEY" in backend_env
    assert "TUTOR_VISION_MODEL" in backend_env
    assert "TUTOR_IMAGE_API_KEY" in backend_env
    assert "TUTOR_IMAGE_MODEL" in backend_env

    openmaic_env = compose["services"]["openmaic"]["environment"]
    assert "TTS_QWEN_API_KEY" in openmaic_env
    assert "TTS_QWEN_BASE_URL" in openmaic_env


def test_prod_env_example_documents_multimodal_keys_without_real_secret_values():
    text = (ROOT / ".env.prod.example").read_text(encoding="utf-8")

    assert "OPENMAIC_TTS_QWEN_API_KEY=replace-openmaic-qwen-tts-api-key" in text
    assert "TUTOR_VISION_API_KEY=replace-tutor-vision-api-key" in text
    assert "TUTOR_IMAGE_API_KEY=replace-tutor-image-api-key" in text
    assert "qwen3.7-plus" in text
    assert "qwen-image-2.0-pro" in text
