from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def test_prod_compose_runs_prebuilt_images_and_passes_tutor_multimodal_env():
    compose = _load("docker-compose.prod.yml")
    backend = compose["services"]["backend"]
    frontend = compose["services"]["frontend"]

    assert backend["image"].startswith("zhijing-classroom-backend:")
    assert frontend["image"].startswith("zhijing-classroom-frontend:")
    assert "build" not in backend
    assert "build" not in frontend

    backend_env = backend["environment"]
    assert "TUTOR_VISION_API_KEY" in backend_env
    assert "TUTOR_VISION_MODEL" in backend_env
    assert "TUTOR_IMAGE_API_KEY" in backend_env
    assert "TUTOR_IMAGE_MODEL" in backend_env
    assert "JWT_ALGORITHM" in backend_env
    assert "OPENMAIC_BASE_URL" in backend_env
    assert "OPENMAIC_PUBLIC_BASE_URL" in backend_env


def test_build_override_adds_build_for_frontend_and_backend():
    override = _load("docker-compose.build.yml")

    assert "build" in override["services"]["backend"]
    assert "build" in override["services"]["frontend"]


def test_prod_env_example_documents_multimodal_keys_without_real_secret_values():
    text = (ROOT / ".env.prod.example").read_text(encoding="utf-8")

    assert "TUTOR_VISION_API_KEY=replace-tutor-vision-api-key" in text
    assert "TUTOR_IMAGE_API_KEY=replace-tutor-image-api-key" in text
    assert "qwen3.7-plus" in text
    assert "qwen-image-2.0-pro" in text
    assert "IMAGE_TAG=" in text
    assert "VOLUME_PREFIX=" in text
