"""多智能体状态 API。

提供 Agent 实时状态推送（SSE）、快照查询（REST）、流水线拓扑查询。
"""

import asyncio
import json
import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.supervisor import Supervisor
from app.core.database import get_db
from app.services import auth as auth_service
from app.services.agent_bus import (
    AgentEventBus,
    get_agent_registry,
    get_message_protocol,
    get_pipeline_definition,
)
from app.services.course_access import require_course_learning_access

router = APIRouter(prefix="/api/agents", tags=["多智能体状态"])
security = HTTPBearer()


class AgentOrchestrationRequest(BaseModel):
    run_id: str | None = None
    course_id: int = Field(..., ge=1)
    task_type: Literal[
        "full_learning_cycle",
        "build_knowledge_graph",
        "plan_path",
        "evaluate_node",
        "assess_course",
        "tutor",
    ] = Field(default="build_knowledge_graph")
    goal_id: int | None = None
    path_id: int | None = None
    node_id: int | None = None
    branch_id: int | None = None
    question: str | None = None
    resource_limit: int = Field(default=3, ge=1, le=10)
    assessment_mode: str | None = None


def _merge_snapshot_with_registry(snapshot: dict) -> list:
    """合并事件总线快照与静态注册表，确保所有 Agent 都有完整字段。"""
    registry = {a["agent_id"]: dict(a) for a in get_agent_registry()}
    for agent_id, live in snapshot.items():
        if agent_id in registry:
            registry[agent_id].update({
                "status": live.get("status", "idle"),
                "step": live.get("step"),
                "percent": live.get("percent"),
                "message": live.get("message"),
                "last_event_time": live.get("timestamp"),
                "event_type": live.get("event_type"),
                "run_id": live.get("run_id"),
            })
    for agent in registry.values():
        agent.setdefault("status", "idle")
    result = sorted(registry.values(), key=lambda a: a["pipeline_order"])
    return result


@router.get("/stream")
async def agent_status_stream(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """SSE 端点：实时推送 Agent 状态事件。"""
    auth_service.get_current_user(cred.credentials, db)
    bus = AgentEventBus()

    async def event_stream():
        loop = asyncio.get_event_loop()

        # 1. 发送当前快照
        snapshot = await loop.run_in_executor(None, bus.get_snapshot)
        merged = _merge_snapshot_with_registry(snapshot)
        yield f"event: snapshot\ndata: {json.dumps(merged, ensure_ascii=False)}\n\n"

        # 2. 持续轮询队列推送事件
        while True:
            try:
                events = await loop.run_in_executor(None, bus.consume, 1.0)
                for evt in events:
                    yield f"event: agent_event\ndata: {json.dumps(evt, ensure_ascii=False)}\n\n"
                # 保活心跳
                yield f"event: heartbeat\ndata: {json.dumps({'time': time.time()})}\n\n"
            except Exception:
                break

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/status")
def get_agent_status(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """REST 兜底：获取所有 Agent 的当前状态快照。"""
    auth_service.get_current_user(cred.credentials, db)
    bus = AgentEventBus()
    snapshot = bus.get_snapshot()
    agents = _merge_snapshot_with_registry(snapshot)
    return {"code": 0, "message": "ok", "data": {"agents": agents}}


@router.get("/pipeline")
def get_pipeline(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取流水线拓扑定义（阶段 + 边关系）。"""
    auth_service.get_current_user(cred.credentials, db)
    pipeline = dict(get_pipeline_definition())
    pipeline["agents"] = get_agent_registry()
    pipeline["message_protocol"] = get_message_protocol()
    return {"code": 0, "message": "ok", "data": pipeline}


@router.post("/orchestrations")
async def start_orchestration(
    req: AgentOrchestrationRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """启动一次真实 LangGraph 多智能体编排，用于赛题演示和业务串联。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, req.course_id)
    run_id = req.run_id or f"agent-run-{uuid.uuid4().hex[:12]}"
    supervisor = Supervisor(event_bus=AgentEventBus())
    result = await supervisor.run({
        "run_id": run_id,
        "db": db,
        "user_id": user.id,
        "course_id": req.course_id,
        "task_type": req.task_type,
        "goal_id": req.goal_id,
        "path_id": req.path_id,
        "node_id": req.node_id,
        "branch_id": req.branch_id,
        "question": req.question,
        "resource_limit": req.resource_limit,
        "assessment_mode": req.assessment_mode,
    })
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "run_id": result.get("run_id") or run_id,
            "status": result.get("global_status"),
            "error_info": result.get("error_info"),
            "trace": result.get("orchestration_trace", []),
            "agent_results": result.get("agent_results", {}),
            "message_protocol": get_message_protocol(),
        },
    }
