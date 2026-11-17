import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def test_start_orchestration_runs_supervisor_and_returns_trace(monkeypatch):
    from app.api import agents as agents_api

    class User:
        id = 42

    class FakeSupervisor:
        def __init__(self, event_bus=None):
            self.event_bus = event_bus

        async def run(self, initial_state):
            assert initial_state["user_id"] == 42
            assert initial_state["course_id"] == 8
            assert initial_state["task_type"] == "build_knowledge_graph"
            assert initial_state["run_id"] == "agent-run-client"
            return {
                "run_id": initial_state["run_id"],
                "global_status": "completed",
                "orchestration_trace": [
                    {
                        "stage": "knowledge_graph",
                        "agent_id": "knowledge_graph",
                        "status": "completed",
                        "summary": "Loaded graph.",
                    }
                ],
                "agent_results": {"knowledge_graph": {"summary": "Loaded graph."}},
                "error_info": None,
            }

    monkeypatch.setattr(agents_api.auth_service, "get_current_user", lambda token, db: User())
    monkeypatch.setattr(agents_api, "Supervisor", FakeSupervisor)
    # 课程访问校验不在本测试范围（由 test_learning_course_access.py 覆盖），
    # 此处 mock 掉以避免真实数据库连接。
    monkeypatch.setattr(agents_api, "require_course_learning_access", lambda db, user_id, course_id: None)

    app = FastAPI()
    app.include_router(agents_api.router)
    client = TestClient(app)

    response = client.post(
        "/api/agents/orchestrations",
        headers={"Authorization": "Bearer test-token"},
        json={"run_id": "agent-run-client", "course_id": 8, "task_type": "build_knowledge_graph"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["run_id"] == "agent-run-client"
    assert body["data"]["status"] == "completed"
    assert body["data"]["trace"][0]["stage"] == "knowledge_graph"
    assert body["data"]["agent_results"]["knowledge_graph"]["summary"] == "Loaded graph."
    assert body["data"]["message_protocol"]["shared_state"] == "SupervisorState"


def test_start_orchestration_rejects_unknown_task_type(monkeypatch):
    from app.api import agents as agents_api

    class User:
        id = 42

    monkeypatch.setattr(agents_api.auth_service, "get_current_user", lambda token, db: User())

    app = FastAPI()
    app.include_router(agents_api.router)
    client = TestClient(app)

    response = client.post(
        "/api/agents/orchestrations",
        headers={"Authorization": "Bearer test-token"},
        json={"course_id": 8, "task_type": "typo_task"},
    )

    assert response.status_code == 422


def test_pipeline_endpoint_exposes_agent_tools_memory_and_protocol(monkeypatch):
    from app.api import agents as agents_api

    class User:
        id = 42

    monkeypatch.setattr(agents_api.auth_service, "get_current_user", lambda token, db: User())

    app = FastAPI()
    app.include_router(agents_api.router)
    client = TestClient(app)

    response = client.get(
        "/api/agents/pipeline",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    doc_agent = next(agent for agent in data["agents"] if agent["agent_id"] == "doc_generator")
    assert "llm_markdown_writer" in doc_agent["tools"]
    assert "resource_generation_history" in doc_agent["memory"]
    assert "AgentCommand" in data["message_protocol"]["messages"]
