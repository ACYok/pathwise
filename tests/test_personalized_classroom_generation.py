import json
import sys
from pathlib import Path
from urllib import request

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.services.openmaic_client import OpenmaicClient
from app.services.personalized_classroom import (
    CLASSROOM_RUNS,
    get_personalized_classroom_status,
    start_personalized_classroom_generation,
)
from app.services.resource import OPENMAIC_CLASSROOM_RESOURCE_TYPE


class FakeOpenmaicClient:
    def __init__(self, start_result=None, status_result=None):
        self.start_result = start_result or {"job_id": "job-1"}
        self.status_result = status_result or {"status": "running"}
        self.started_specs = []
        self.status_job_ids = []

    def start_zhijing_classroom(self, spec):
        self.started_specs.append(spec)
        return self.start_result

    def get_generation_status(self, job_id):
        self.status_job_ids.append(job_id)
        return self.status_result


class _FakeHttpResponse:
    def __init__(self, body: dict):
        self._body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return self._body


def _seed_classroom_inputs(db: Session, *, user_id=7, course_id=2, knowledge_node_id="linear-regression"):
    db.add(Course(id=course_id, name="Machine Learning", description="Regression"))
    db.add(
        StudentProfile(
            user_id=user_id,
            major="Software Engineering",
            grade="junior",
            weak_points="loss,gradient",
            resource_blueprint_json=json.dumps({"prefer": ["doc"]}),
            status="completed",
        )
    )
    path = LearningPath(user_id=user_id, course_id=course_id, status="active")
    db.add(path)
    db.flush()
    db.add(
        LearningPathNode(
            id=31,
            path_id=path.id,
            knowledge_node_id=knowledge_node_id,
            order_index=1,
            status="active",
            personalization_strategy="remedial",
            resource_plan_json=json.dumps(["doc"]),
            task_profile_json=json.dumps({"practice_level": "guided"}),
        )
    )
    db.add(
        ResourceItem(
            id=101,
            user_id=user_id,
            knowledge_node_id=knowledge_node_id,
            course_id=course_id,
            resource_type="doc",
            title="Linear regression notes",
            content="MSE explains model error",
            status="published",
        )
    )
    db.commit()


def _new_db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_openmaic_client_posts_zhijing_spec_to_native_generate_classroom_endpoint(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["timeout"] = timeout
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeHttpResponse({"success": True, "jobId": "job-direct", "status": "queued"})

    monkeypatch.setattr(request, "urlopen", fake_urlopen)

    result = OpenmaicClient(base_url="http://localhost:3000", timeout=12).start_zhijing_classroom(
        {
            "brand": {"product_name": "智径互动课堂", "adapter": "zhijing-openmaic-v1"},
            "course": {"name": "机器学习", "description": "回归与分类"},
            "knowledge_node": {"id": "linear-regression", "name": "线性回归"},
            "student_profile": {
                "learning_goal": "掌握参数更新",
                "cognitive_style": "案例驱动",
                "resource_preference": "视频+练习",
                "weak_points": ["损失函数"],
            },
            "learning_context": {
                "personalization_strategy": "remedial",
                "depth": "deep",
                "remediation_strategy": "先可视化损失函数",
                "success_criteria": "能解释 MSE",
            },
            "classroom_strategy": {"must_focus_on": ["损失函数", "梯度下降"]},
            "resource_bundle": {
                "source_resource_ids": [101, 102],
                "text": "MSE 是常用损失函数",
            },
        }
    )

    assert result["jobId"] == "job-direct"
    assert captured["url"] == "http://localhost:3000/api/generate-classroom"
    assert captured["method"] == "POST"
    assert captured["timeout"] == 12
    assert captured["body"]["agentMode"] == "generate"
    assert captured["body"]["enableWebSearch"] is True
    assert captured["body"]["enableImageGeneration"] is False
    assert captured["body"]["enableVideoGeneration"] is False
    assert captured["body"]["enableTTS"] is False
    assert "线性回归" in captured["body"]["requirement"]
    assert "损失函数、梯度下降" in captured["body"]["requirement"]
    assert "MSE 是常用损失函数" in captured["body"]["pdfContent"]["text"]


def test_start_personalized_classroom_generation_reuses_existing_published_classroom_without_client_call():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient()
    with _new_db() as db:
        _seed_classroom_inputs(db)
        db.add(
            ResourceItem(
                id=301,
                user_id=7,
                knowledge_node_id="linear-regression",
                course_id=2,
                resource_type=OPENMAIC_CLASSROOM_RESOURCE_TYPE,
                title="Existing classroom",
                content="http://localhost:3000/classroom/existing-content",
                metadata_json={"classroom_url": "http://localhost:3000/classroom/existing-metadata"},
                status="published",
            )
        )
        db.commit()

        result = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            client=client,
        )

    assert result["status"] == "ready"
    assert result["resource_id"] == 301
    assert result["classroom_url"] == "http://localhost:3000/classroom/existing-metadata"
    assert result["openmaic_job_id"] is None
    assert result["message"]
    assert client.started_specs == []
    assert CLASSROOM_RUNS == {}


def test_start_personalized_classroom_generation_force_regenerate_starts_openmaic_run():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-force"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        db.add(
            ResourceItem(
                id=301,
                user_id=7,
                knowledge_node_id="linear-regression",
                course_id=2,
                resource_type=OPENMAIC_CLASSROOM_RESOURCE_TYPE,
                title="Existing classroom",
                content="http://localhost:3000/classroom/existing",
                status="published",
            )
        )
        db.commit()

        result = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            force_regenerate=True,
            client=client,
        )

    assert result["status"] == "running"
    assert result["resource_id"] is None
    assert result["classroom_url"] is None
    assert result["openmaic_job_id"] == "job-force"
    assert result["run_id"] in CLASSROOM_RUNS
    assert CLASSROOM_RUNS[result["run_id"]]["openmaic_job_id"] == "job-force"
    assert client.started_specs[0]["knowledge_node"]["id"] == "linear-regression"


def test_start_personalized_classroom_generation_accepts_openmaic_camel_case_job_id():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"jobId": "job-camel"})
    with _new_db() as db:
        _seed_classroom_inputs(db)

        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            force_regenerate=True,
            client=client,
        )
        client.status_result = {
            "status": "running",
            "step": "generate_scene_content",
            "progress": 42,
            "message": "Generating scene 2 of 5",
            "scenesGenerated": 2,
            "totalScenes": 5,
        }

        result = get_personalized_classroom_status(db, start["run_id"], user_id=7, client=client)

    assert start["status"] == "running"
    assert start["progress_percent"] == 0
    assert start["progress_step"] == "queued"
    assert start["openmaic_job_id"] == "job-camel"
    assert CLASSROOM_RUNS[start["run_id"]]["openmaic_job_id"] == "job-camel"
    assert result["openmaic_job_id"] == "job-camel"
    assert result["progress_percent"] == 42
    assert result["progress_step"] == "generate_scene_content"
    assert result["progress_message"] == "Generating scene 2 of 5"
    assert result["scenes_generated"] == 2
    assert result["total_scenes"] == 5
    assert client.status_job_ids == ["job-camel"]


def test_start_personalized_classroom_generation_returns_error_for_openmaic_success_false():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"success": False, "error": "invalid classroom input"})
    with _new_db() as db:
        _seed_classroom_inputs(db)

        result = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            force_regenerate=True,
            client=client,
        )

    assert result["status"] == "error"
    assert "invalid classroom input" in result["message"]
    assert result["resource_id"] is None
    assert result["openmaic_job_id"] is None
    assert CLASSROOM_RUNS == {}


def test_start_personalized_classroom_generation_errors_when_openmaic_job_id_is_missing():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"status": "queued"})
    with _new_db() as db:
        _seed_classroom_inputs(db)

        result = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            force_regenerate=True,
            client=client,
        )

    assert result["status"] == "error"
    assert "job id" in result["message"].lower()
    assert result["openmaic_job_id"] is None
    assert CLASSROOM_RUNS == {}


def test_get_personalized_classroom_status_saves_succeeded_openmaic_job_with_metadata():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-save"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            branch_id=5,
            force_regenerate=True,
            client=client,
        )
        client.status_result = {
            "status": "succeeded",
            "classroom_id": "classroom-1",
            "classroom_url": "http://localhost:3000/classroom/classroom-1",
            "scenes_count": 4,
        }
        commit_count = 0
        original_commit = db.commit

        def counting_commit():
            nonlocal commit_count
            commit_count += 1
            return original_commit()

        db.commit = counting_commit

        result = get_personalized_classroom_status(db, start["run_id"], user_id=7, client=client)
        saved = db.get(ResourceItem, result["resource_id"])

    assert result["status"] == "ready"
    assert commit_count == 1
    assert result["resource_id"] == saved.id
    assert result["classroom_url"] == "http://localhost:3000/classroom/classroom-1"
    assert result["openmaic_job_id"] == "job-save"
    assert saved.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE
    assert saved.content == "http://localhost:3000/classroom/classroom-1"
    assert saved.metadata_json["engine"] == "OpenMAIC"
    assert saved.metadata_json["adapter"] == "zhijing-openmaic-v1"
    assert saved.metadata_json["personalization_version"] == "zhijing-openmaic-v1"
    assert saved.metadata_json["focus_weak_points"] == ["loss", "gradient"]
    assert saved.metadata_json["path_node_id"] == 31
    assert saved.metadata_json["branch_id"] == 5


def test_get_personalized_classroom_status_saves_nested_camel_case_openmaic_result():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-nested"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            force_regenerate=True,
            client=client,
        )
        client.status_result = {
            "status": "completed",
            "result": {
                "classroomId": "cls-1",
                "url": "http://openmaic/classroom/cls-1",
                "scenesCount": 4,
            },
        }

        result = get_personalized_classroom_status(db, start["run_id"], user_id=7, client=client)
        saved = db.get(ResourceItem, result["resource_id"])

    assert result["status"] == "ready"
    assert result["classroom_url"] == "http://openmaic/classroom/cls-1"
    assert saved.content == "http://openmaic/classroom/cls-1"
    assert saved.metadata_json["classroom_id"] == "cls-1"
    assert saved.metadata_json["classroom_url"] == "http://openmaic/classroom/cls-1"
    assert saved.metadata_json["scenes_count"] == 4


def test_get_personalized_classroom_status_rewrites_internal_openmaic_url_to_public_origin(monkeypatch):
    monkeypatch.setattr(settings, "openmaic_base_url", "http://openmaic:3000")
    monkeypatch.setattr(settings, "openmaic_public_base_url", "http://121.41.122.116:3000")
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-public-url"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            force_regenerate=True,
            client=client,
        )
        client.status_result = {
            "status": "succeeded",
            "classroom_id": "classroom-public",
            "classroom_url": "http://openmaic:3000/classroom/classroom-public",
            "scenes_count": 2,
        }

        result = get_personalized_classroom_status(db, start["run_id"], user_id=7, client=client)
        saved = db.get(ResourceItem, result["resource_id"])

    assert result["status"] == "ready"
    assert result["classroom_url"] == "http://121.41.122.116:3000/classroom/classroom-public"
    assert saved.content == "http://121.41.122.116:3000/classroom/classroom-public"
    assert saved.metadata_json["classroom_url"] == "http://121.41.122.116:3000/classroom/classroom-public"


def test_get_personalized_classroom_status_recovers_run_from_token_after_restart():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-recover"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            branch_id=5,
            force_regenerate=True,
            client=client,
        )
        run_id = start["run_id"]
        assert run_id.startswith("zj_")
        CLASSROOM_RUNS.clear()
        client.status_result = {
            "status": "succeeded",
            "classroom_id": "classroom-recovered",
            "classroom_url": "http://localhost:3000/classroom/classroom-recovered",
            "scenes_count": 3,
        }

        result = get_personalized_classroom_status(db, run_id, user_id=7, client=client)
        saved = db.get(ResourceItem, result["resource_id"])

    assert result["status"] == "ready"
    assert result["classroom_url"] == "http://localhost:3000/classroom/classroom-recovered"
    assert result["openmaic_job_id"] == "job-recover"
    assert saved.metadata_json["source_resource_ids"] == [101]
    assert saved.metadata_json["focus_weak_points"] == ["loss", "gradient"]
    assert saved.metadata_json["path_node_id"] == 31
    assert saved.metadata_json["branch_id"] == 5


def test_get_personalized_classroom_status_rejects_recovered_run_for_wrong_user():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-wrong-user"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="Linear Regression",
            force_regenerate=True,
            client=client,
        )
        run_id = start["run_id"]
        CLASSROOM_RUNS.clear()
        client.status_result = {
            "status": "succeeded",
            "classroom_id": "classroom-wrong-user",
            "classroom_url": "http://localhost:3000/classroom/classroom-wrong-user",
        }

        result = get_personalized_classroom_status(db, run_id, user_id=99, client=client)

    assert result["status"] == "not_found"
    assert client.status_job_ids == []
    assert CLASSROOM_RUNS == {}


def test_get_personalized_classroom_status_returns_error_for_failed_job():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-fail"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            force_regenerate=True,
            client=client,
        )
        client.status_result = {"status": "failed", "message": "generation failed"}

        result = get_personalized_classroom_status(db, start["run_id"], user_id=7, client=client)

    assert result["status"] == "error"
    assert result["message"] == "generation failed"
    assert result["resource_id"] is None
    assert result["openmaic_job_id"] == "job-fail"


def test_get_personalized_classroom_status_marks_error_for_openmaic_success_false():
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient(start_result={"job_id": "job-protocol-error"})
    with _new_db() as db:
        _seed_classroom_inputs(db)
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            force_regenerate=True,
            client=client,
        )
        client.status_result = {"success": False, "message": "poll rejected"}

        result = get_personalized_classroom_status(db, start["run_id"], user_id=7, client=client)

    assert result["status"] == "error"
    assert "poll rejected" in result["message"]
    assert result["resource_id"] is None
    assert result["openmaic_job_id"] == "job-protocol-error"
    assert CLASSROOM_RUNS[start["run_id"]]["status"] == "error"


def test_get_personalized_classroom_status_returns_not_found_for_missing_run():
    CLASSROOM_RUNS.clear()
    with _new_db() as db:
        result = get_personalized_classroom_status(db, "missing-run", user_id=7, client=FakeOpenmaicClient())

    assert result["status"] == "not_found"
    assert result["run_id"] == "missing-run"
    assert result["resource_id"] is None
    assert result["classroom_url"] is None
    assert result["openmaic_job_id"] is None


def _mock_openmaic_response(monkeypatch, body: bytes):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def read(self):
            return body

    monkeypatch.setattr(request, "urlopen", lambda req, timeout: FakeResponse())


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (b"", "empty response"),
        (b"not json", "invalid JSON"),
        (b'["unexpected"]', "invalid response"),
        (b'{"success": false, "details": "adapter failed"}', "adapter failed"),
    ],
)
def test_openmaic_client_raises_runtime_error_for_malformed_response(monkeypatch, body, message):
    _mock_openmaic_response(monkeypatch, body)

    with pytest.raises(RuntimeError, match=message):
        OpenmaicClient()._request_json("GET", "/api/generate-classroom/job-1")


def test_openmaic_client_raises_runtime_error_for_success_false(monkeypatch):
    _mock_openmaic_response(monkeypatch, b'{"success": false, "details": "adapter failed"}')

    with pytest.raises(RuntimeError, match="adapter failed"):
        OpenmaicClient()._request_json("GET", "/api/generate-classroom/job-1")
