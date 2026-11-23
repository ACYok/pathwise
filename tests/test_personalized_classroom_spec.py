import asyncio
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.base import AgentInput
from app.agents.classroom_agent import PersonalizedClassroomAgent
from app.agents.messages import AgentStatus
from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.schemas.classroom import (
    ClassroomEventRequest,
    ClassroomRunResponse,
    GeneratePersonalizedClassroomRequest,
)
from app.services.personalized_classroom import build_personalized_classroom_spec


def test_build_personalized_classroom_spec_uses_profile_path_resources_and_strategy():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(Course(id=2, name="机器学习", description="回归、分类与模型评估"))
        db.add(
            StudentProfile(
                user_id=7,
                major="软件工程",
                grade="大二",
                knowledge_base="掌握 Python 基础",
                learning_goal="能独立解释线性回归并完成实验",
                learning_pace="中等",
                cognitive_style="案例驱动",
                weak_points="损失函数、梯度下降",
                resource_preference="视频+练习",
                resource_blueprint_json=json.dumps(
                    {"prefer": ["video", "quiz"], "avoid": ["long_text"]},
                    ensure_ascii=False,
                ),
                status="completed",
            )
        )
        path = LearningPath(user_id=7, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(
            LearningPathNode(
                id=31,
                path_id=path.id,
                knowledge_node_id="linear-regression",
                order_index=1,
                status="active",
                depth="deep",
                personalization_strategy="remedial",
                resource_plan_json=json.dumps(["doc", "video", "quiz"], ensure_ascii=False),
                task_profile_json=json.dumps({"practice_level": "guided"}, ensure_ascii=False),
                success_criteria="能够写出 MSE 并解释参数更新",
                remediation_strategy="先用可视化演示损失函数，再给小题巩固",
                priority_score=86,
            )
        )
        db.add_all(
            [
                ResourceItem(
                    id=101,
                    user_id=7,
                    knowledge_node_id="linear-regression",
                    course_id=2,
                    resource_type="doc",
                    title="线性回归讲义",
                    content="MSE 是常用损失函数",
                    status="published",
                ),
                ResourceItem(
                    id=102,
                    user_id=7,
                    knowledge_node_id="linear-regression",
                    course_id=2,
                    resource_type="quiz",
                    title="线性回归测验",
                    content='{"questions":[{"stem":"MSE 的作用是什么？"}]}',
                    status="published",
                ),
                ResourceItem(
                    id=103,
                    user_id=7,
                    knowledge_node_id="linear-regression",
                    course_id=2,
                    resource_type="openmaic_classroom",
                    title="旧课堂",
                    content="http://localhost:3000/classroom/old",
                    status="published",
                ),
            ]
        )
        db.commit()

        spec = build_personalized_classroom_spec(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="线性回归",
        )

    assert spec["brand"]["product_name"] == "智径互动课堂"
    assert spec["brand"]["engine"] == "OpenMAIC"
    assert spec["brand"]["adapter"] == "zhijing-openmaic-v1"
    assert spec["course"]["name"] == "机器学习"
    assert spec["knowledge_node"]["id"] == "linear-regression"
    assert spec["knowledge_node"]["name"] == "线性回归"
    assert spec["student_profile"]["cognitive_style"] == "案例驱动"
    assert spec["student_profile"]["weak_points"] == ["损失函数", "梯度下降"]
    assert spec["student_profile"]["resource_blueprint"] == {
        "prefer": ["video", "quiz"],
        "avoid": ["long_text"],
    }
    assert spec["learning_context"]["path_node_id"] == 31
    assert spec["learning_context"]["personalization_strategy"] == "remedial"
    assert spec["learning_context"]["success_criteria"] == "能够写出 MSE 并解释参数更新"
    assert spec["learning_context"]["resource_plan"] == ["doc", "video", "quiz"]
    assert spec["learning_context"]["task_profile"] == {"practice_level": "guided"}
    assert spec["classroom_strategy"]["must_focus_on"] == ["损失函数", "梯度下降"]
    assert spec["resource_bundle"]["source_resource_ids"] == [101, 102]
    assert "线性回归讲义" in spec["resource_bundle"]["text"]
    assert "旧课堂" not in spec["resource_bundle"]["text"]


def test_build_personalized_classroom_spec_handles_invalid_json_filters_and_caps_resources():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(Course(id=3, name="Statistics", description="Regression basics"))
        db.add(
            StudentProfile(
                user_id=8,
                major="Software Engineering",
                grade="junior",
                knowledge_base="Python",
                learning_goal="Explain gradient descent",
                learning_pace="fast",
                cognitive_style="case based",
                weak_points="loss, gradient，bias、variance；noise\noutlier",
                resource_preference="quiz",
                resource_blueprint_json="{bad json",
                status="completed",
            )
        )
        path = LearningPath(user_id=8, course_id=3, status="active")
        other_path = LearningPath(user_id=9, course_id=3, status="active")
        db.add_all([path, other_path])
        db.flush()
        db.add_all(
            [
                LearningPathNode(
                    id=41,
                    path_id=path.id,
                    knowledge_node_id="gradient-descent",
                    order_index=1,
                    status="active",
                    personalization_strategy="remedial",
                    resource_plan_json="{bad json",
                    task_profile_json='["not", "a", "dict"]',
                ),
                LearningPathNode(
                    id=42,
                    path_id=other_path.id,
                    knowledge_node_id="gradient-descent",
                    order_index=1,
                    status="active",
                    personalization_strategy="wrong-user",
                    resource_plan_json=json.dumps(["video"]),
                    task_profile_json=json.dumps({"practice_level": "wrong"}),
                ),
            ]
        )
        long_content = ("A" * 2400) + "TRUNCATED"
        db.add_all(
            [
                ResourceItem(
                    id=205,
                    user_id=8,
                    knowledge_node_id="gradient-descent",
                    course_id=3,
                    resource_type="quiz",
                    title="Second by id",
                    content="included quiz",
                    status="published",
                ),
                ResourceItem(
                    id=201,
                    user_id=8,
                    knowledge_node_id="gradient-descent",
                    course_id=3,
                    resource_type="doc",
                    title="First by id",
                    content=long_content,
                    status="published",
                ),
                ResourceItem(
                    id=202,
                    user_id=99,
                    knowledge_node_id="gradient-descent",
                    course_id=3,
                    resource_type="doc",
                    title="Wrong user",
                    content="excluded",
                    status="published",
                ),
                ResourceItem(
                    id=203,
                    user_id=8,
                    knowledge_node_id="gradient-descent",
                    course_id=99,
                    resource_type="doc",
                    title="Wrong course",
                    content="excluded",
                    status="published",
                ),
                ResourceItem(
                    id=204,
                    user_id=8,
                    knowledge_node_id="other-node",
                    course_id=3,
                    resource_type="doc",
                    title="Wrong node",
                    content="excluded",
                    status="published",
                ),
                ResourceItem(
                    id=206,
                    user_id=8,
                    knowledge_node_id="gradient-descent",
                    course_id=3,
                    resource_type="doc",
                    title="Draft resource",
                    content="excluded",
                    status="draft",
                ),
                ResourceItem(
                    id=207,
                    user_id=8,
                    knowledge_node_id="gradient-descent",
                    course_id=3,
                    resource_type="openmaic_classroom",
                    title="Existing classroom",
                    content="excluded",
                    status="published",
                ),
            ]
        )
        db.commit()

        spec = build_personalized_classroom_spec(
            db,
            user_id=8,
            course_id=3,
            knowledge_node_id="gradient-descent",
            node_name="Gradient Descent",
        )

    assert spec["student_profile"]["weak_points"] == [
        "loss",
        "gradient",
        "bias",
        "variance",
        "noise",
        "outlier",
    ]
    assert spec["student_profile"]["resource_blueprint"] == {}
    assert spec["learning_context"]["path_node_id"] == 41
    assert spec["learning_context"]["personalization_strategy"] == "remedial"
    assert spec["learning_context"]["resource_plan"] == []
    assert spec["learning_context"]["task_profile"] == {}
    assert spec["resource_bundle"]["source_resource_ids"] == [201, 205]
    assert [item["id"] for item in spec["resource_bundle"]["items"]] == [201, 205]
    assert len(spec["resource_bundle"]["items"][0]["content"]) == 2400
    assert "TRUNCATED" not in spec["resource_bundle"]["text"]
    assert "Wrong user" not in spec["resource_bundle"]["text"]
    assert "Wrong course" not in spec["resource_bundle"]["text"]
    assert "Wrong node" not in spec["resource_bundle"]["text"]
    assert "Draft resource" not in spec["resource_bundle"]["text"]
    assert "Existing classroom" not in spec["resource_bundle"]["text"]


def test_build_personalized_classroom_spec_uses_requested_branching_path_node():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(Course(id=4, name="Algorithms", description="Graph algorithms"))
        db.add(StudentProfile(user_id=10, weak_points="cycles", status="completed"))
        path = LearningPath(user_id=10, course_id=4, status="active")
        wrong_user_path = LearningPath(user_id=99, course_id=4, status="active")
        wrong_course_path = LearningPath(user_id=10, course_id=99, status="active")
        db.add_all([path, wrong_user_path, wrong_course_path])
        db.flush()
        active_node = LearningPathNode(
            id=501,
            path_id=path.id,
            knowledge_node_id="graph-search",
            order_index=1,
            status="active",
            personalization_strategy="active-node-should-not-win",
            success_criteria="active success",
            remediation_strategy="active remediation",
            priority_score=10,
        )
        branch_node = LearningPathNode(
            id=502,
            path_id=path.id,
            knowledge_node_id="graph-search",
            order_index=2,
            status="branching",
            depth="deep",
            personalization_strategy="branch-remediation",
            resource_plan_json=json.dumps(["simulation", "quiz"]),
            task_profile_json=json.dumps({"branch": "cycle-detection"}),
            success_criteria="Explain cycle handling and pass branch quiz",
            remediation_strategy="Review DFS tree edges before retrying",
            priority_score=91,
        )
        wrong_user_node = LearningPathNode(
            id=503,
            path_id=wrong_user_path.id,
            knowledge_node_id="graph-search",
            order_index=1,
            status="branching",
            personalization_strategy="wrong-user",
        )
        wrong_course_node = LearningPathNode(
            id=504,
            path_id=wrong_course_path.id,
            knowledge_node_id="graph-search",
            order_index=1,
            status="branching",
            personalization_strategy="wrong-course",
        )
        db.add_all([active_node, branch_node, wrong_user_node, wrong_course_node])
        db.flush()
        db.add(LearningPathBranch(id=700, node_id=branch_node.id, reason="Needs reinforcement"))
        db.commit()

        spec = build_personalized_classroom_spec(
            db,
            user_id=10,
            course_id=4,
            knowledge_node_id="graph-search",
            node_name="Graph Search",
            branch_id=700,
        )

    assert spec["learning_context"]["path_node_id"] == 502
    assert spec["learning_context"]["branch_id"] == 700
    assert spec["learning_context"]["depth"] == "deep"
    assert spec["learning_context"]["personalization_strategy"] == "branch-remediation"
    assert spec["learning_context"]["resource_plan"] == ["simulation", "quiz"]
    assert spec["learning_context"]["task_profile"] == {"branch": "cycle-detection"}
    assert spec["learning_context"]["success_criteria"] == "Explain cycle handling and pass branch quiz"
    assert spec["learning_context"]["remediation_strategy"] == "Review DFS tree edges before retrying"
    assert spec["learning_context"]["priority_score"] == 91
    assert spec["classroom_strategy"]["strategy"] == "branch-remediation"
    assert spec["classroom_strategy"]["remediation"] == "Review DFS tree edges before retrying"


def test_personalized_classroom_agent_build_spec_delegates_to_service(monkeypatch):
    captured = {}

    def fake_build_spec(db, **kwargs):
        captured["db"] = db
        captured["kwargs"] = kwargs
        return {"delegated": True}

    monkeypatch.setattr(
        "app.agents.classroom_agent.build_personalized_classroom_spec",
        fake_build_spec,
    )

    db = object()
    spec = PersonalizedClassroomAgent().build_spec(
        db,
        user_id=7,
        course_id=2,
        knowledge_node_id="linear-regression",
        node_name="Linear Regression",
        branch_id=5,
    )

    assert spec == {"delegated": True}
    assert captured == {
        "db": db,
        "kwargs": {
            "user_id": 7,
            "course_id": 2,
            "knowledge_node_id": "linear-regression",
            "node_name": "Linear Regression",
            "branch_id": 5,
        },
    }


def test_classroom_schema_contracts_are_strong_for_later_api_use():
    request = GeneratePersonalizedClassroomRequest(course_id=2, knowledge_node_id="linear-regression")
    assert request.force_regenerate is False

    response = ClassroomRunResponse(
        run_id="run-1",
        status="queued",
        message="queued",
        resource_id=123,
        classroom_url="http://localhost:3000/classroom/new",
        openmaic_job_id="job-1",
    )
    assert response.run_id == "run-1"
    assert response.status == "queued"
    assert response.resource_id == 123
    assert response.classroom_url == "http://localhost:3000/classroom/new"
    assert response.openmaic_job_id == "job-1"
    assert response.poll_interval_ms == 3000
    assert not hasattr(response, "job_id")

    event = ClassroomEventRequest(
        resource_id=123,
        course_id=2,
        knowledge_node_id="linear-regression",
        event_type="feedback",
        progress_percent=80,
        duration_seconds=12,
        rating=5,
        note="useful",
    )
    assert event.resource_id == 123

    invalid_payloads = [
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "n", "event_type": "opened"},
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "", "event_type": "viewed"},
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "   ", "event_type": "viewed"},
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "n", "event_type": "viewed", "progress_percent": 101},
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "n", "event_type": "viewed", "duration_seconds": -1},
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "n", "event_type": "feedback", "rating": 6},
        {"resource_id": 123, "course_id": 2, "knowledge_node_id": "n", "event_type": "feedback", "note": "x" * 1001},
    ]
    with pytest.raises(ValidationError):
        GeneratePersonalizedClassroomRequest(course_id=2, knowledge_node_id="")
    with pytest.raises(ValidationError):
        GeneratePersonalizedClassroomRequest(course_id=2, knowledge_node_id="   ")
    for payload in invalid_payloads:
        with pytest.raises(ValidationError):
            ClassroomEventRequest(**payload)


def test_personalized_classroom_agent_run_sets_done_status_on_success(monkeypatch):
    def fake_build_spec(db, **kwargs):
        return {"db": db, **kwargs}

    monkeypatch.setattr(
        "app.agents.classroom_agent.build_personalized_classroom_spec",
        fake_build_spec,
    )
    agent = PersonalizedClassroomAgent()
    db = object()

    output = asyncio.run(
        agent.run(
            AgentInput(
                task_data={
                    "user_id": "7",
                    "course_id": "2",
                    "knowledge_node_id": "linear-regression",
                    "node_name": "Linear Regression",
                },
                context={"db": db},
            )
        )
    )

    assert output.status is AgentStatus.DONE
    assert agent.status is AgentStatus.DONE
    assert output.data["spec"]["user_id"] == 7
    assert output.data["spec"]["course_id"] == 2


def test_personalized_classroom_agent_run_sets_error_status_for_missing_db():
    agent = PersonalizedClassroomAgent()

    output = asyncio.run(
        agent.run(
            AgentInput(
                task_data={"user_id": 7, "course_id": 2, "knowledge_node_id": "linear-regression"},
                context={},
            )
        )
    )

    assert output.status is AgentStatus.ERROR
    assert agent.status is AgentStatus.ERROR
    assert "db" in output.error


def test_personalized_classroom_agent_run_sets_error_status_for_missing_required_field():
    agent = PersonalizedClassroomAgent()

    output = asyncio.run(
        agent.run(
            AgentInput(
                task_data={"user_id": 7, "course_id": 2},
                context={"db": object()},
            )
        )
    )

    assert output.status is AgentStatus.ERROR
    assert agent.status is AgentStatus.ERROR
    assert "knowledge_node_id" in output.error
