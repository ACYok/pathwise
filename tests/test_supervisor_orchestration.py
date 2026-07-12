import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def test_full_learning_cycle_runs_agents_as_a_real_pipeline():
    from app.agents.supervisor import Supervisor

    calls = []

    async def profile_stage(state):
        calls.append("profile")
        return {"profile": {"major": "computer science", "resource_preference": "visual"}}

    async def profile_resources_stage(state):
        calls.append("profile_resources")
        profile = state["agent_results"]["profile"]["profile"]
        assert profile["resource_preference"] == "visual"
        return {"resource_blueprint": {"preferred_resource_types": ["video", "mindmap"]}}

    async def path_stage(state):
        calls.append("path_planner")
        assert state["agent_results"]["profile"]["profile"]["resource_preference"] == "visual"
        assert state["agent_results"]["profile_resources"]["resource_blueprint"] == {
            "preferred_resource_types": ["video", "mindmap"]
        }
        return {
            "path": {
                "id": 11,
                "nodes": [
                    {
                        "id": 101,
                        "knowledge_node_id": "kn-1",
                        "knowledge_node_name": "Process Scheduling",
                        "resource_plan": ["video", "mindmap"],
                    }
                ],
            }
        }

    async def resource_stage(state):
        calls.append("resource_generators")
        node = state["agent_results"]["path_planner"]["path"]["nodes"][0]
        assert node["resource_plan"] == ["video", "mindmap"]
        return {"resources": [{"knowledge_node_id": node["knowledge_node_id"], "status": "started"}]}

    async def evaluation_stage(state):
        calls.append("evaluator")
        assert state["agent_results"]["resource_generators"]["resources"][0]["status"] == "started"
        return {"evaluation": {"passed": True, "score": 88, "weak_points": ["timing"]}}

    async def profile_update_stage(state):
        calls.append("profile_update")
        assert state["agent_results"]["evaluator"]["evaluation"]["score"] == 88
        return {"profile_update": {"version": 2, "weak_points": "timing"}}

    async def path_adjustment_stage(state):
        calls.append("path_adjuster")
        assert state["agent_results"]["profile_update"]["profile_update"]["version"] == 2
        return {"path_adjustment": {"adjusted": True, "next_node_suggestion": "locks"}}

    async def tutor_stage(state):
        calls.append("tutor")
        assert state["agent_results"]["path_adjuster"]["path_adjustment"]["adjusted"] is True
        return {"tutor": {"answer": "Review lock ordering with a diagram."}}

    supervisor = Supervisor(
        stage_handlers={
            "profile": profile_stage,
            "profile_resources": profile_resources_stage,
            "path_planner": path_stage,
            "resource_generators": resource_stage,
            "evaluator": evaluation_stage,
            "profile_update": profile_update_stage,
            "path_adjuster": path_adjustment_stage,
            "tutor": tutor_stage,
        }
    )

    result = asyncio.run(
        supervisor.run(
            {
                "user_id": 7,
                "course_id": 3,
                "task_type": "full_learning_cycle",
                "question": "How should I study the next node?",
            }
        )
    )

    assert calls == [
        "profile",
        "profile_resources",
        "path_planner",
        "resource_generators",
        "evaluator",
        "profile_update",
        "path_adjuster",
        "tutor",
    ]
    assert result["global_status"] == "completed"
    assert result["agent_results"]["tutor"]["tutor"]["answer"].startswith("Review")
    assert [item["stage"] for item in result["orchestration_trace"]] == calls


def test_agent_pipeline_definition_exposes_profile_and_path_adjustment_agents():
    from app.services.agent_bus import (
        get_agent_registry,
        get_message_protocol,
        get_pipeline_definition,
    )

    registry_ids = {agent["agent_id"] for agent in get_agent_registry()}
    registry_by_id = {agent["agent_id"]: agent for agent in get_agent_registry()}
    assert "knowledge_graph" in registry_ids
    assert "profile_builder" in registry_ids
    assert "path_adjuster" in registry_ids
    assert "doc_generator" in registry_ids
    assert "quiz_generator" in registry_ids
    assert "mindmap_generator" in registry_ids
    assert "code_generator" in registry_ids
    assert "video_generator" in registry_ids
    assert registry_by_id["knowledge_graph"]["name"] == "知识图谱服务阶段"
    assert registry_by_id["profile_builder"]["name"] == "画像构建服务阶段"
    assert registry_by_id["path_planner"]["name"] == "路径规划Agent"

    for agent in get_agent_registry():
        assert agent["tools"], f"{agent['agent_id']} should expose dedicated tools"
        assert agent["memory"], f"{agent['agent_id']} should expose dedicated memory"

    pipeline = get_pipeline_definition()
    edges = {(edge["from"], edge["to"]) for edge in pipeline["edges"]}
    assert ("knowledge_graph", "profile_builder") in edges
    assert ("profile_builder", "path_planner") in edges
    assert ("node_evaluator", "path_adjuster") in edges
    assert ("path_adjuster", "tutor") in edges

    protocol = get_message_protocol()
    assert protocol["shared_state"] == "SupervisorState"
    assert {"AgentCommand", "AgentProgress", "AgentResult", "AgentError"}.issubset(
        set(protocol["messages"])
    )
    assert "agent_results" in protocol["handoff_fields"]


def test_evaluate_node_routes_from_real_evaluator_result():
    from app.agents.supervisor import Supervisor

    calls = []

    async def evaluation_stage(state):
        calls.append("evaluator")
        return {"evaluation": {"passed": True, "score": 91}}

    async def profile_update_stage(state):
        calls.append("profile_update")
        assert state["eval_passed"] is True
        return {"profile_update": {"updated": True}}

    async def path_adjustment_stage(state):
        calls.append("path_adjuster")
        assert state["agent_results"]["profile_update"]["profile_update"]["updated"] is True
        return {"path_adjustment": {"adjusted": True}}

    supervisor = Supervisor(
        stage_handlers={
            "evaluator": evaluation_stage,
            "profile_update": profile_update_stage,
            "path_adjuster": path_adjustment_stage,
        }
    )

    result = asyncio.run(
        supervisor.run({"user_id": 7, "course_id": 3, "task_type": "evaluate_node", "node_id": 101})
    )

    assert calls == ["evaluator", "profile_update", "path_adjuster"]
    assert result["eval_passed"] is True


def test_supervisor_events_include_run_id_for_frontend_workflow():
    from app.agents.supervisor import Supervisor

    events = []

    class EventBus:
        def publish(self, event):
            events.append(event)

    async def graph_stage(state):
        return {"graph": {"nodes": []}, "summary": "Loaded graph for workflow demo."}

    supervisor = Supervisor(
        stage_handlers={"knowledge_graph": graph_stage},
        event_bus=EventBus(),
    )

    result = asyncio.run(
        supervisor.run({
            "run_id": "run-demo-1",
            "user_id": 7,
            "course_id": 3,
            "task_type": "build_knowledge_graph",
        })
    )

    assert result["run_id"] == "run-demo-1"
    assert [event["run_id"] for event in events] == ["run-demo-1", "run-demo-1"]
    assert events[0]["event_type"] == "supervisor_stage"
