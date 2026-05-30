"""多智能体状态 API。

提供 Agent 实时状态推送（SSE）、快照查询（REST）、流水线拓扑查询。
"""

import asyncio
import json
import time

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services import auth as auth_service
from app.services.agent_bus import AgentEventBus, get_agent_registry, get_pipeline_definition

router = APIRouter(prefix="/api/agents", tags=["多智能体状态"])
security = HTTPBearer()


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
            })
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
    return {"code": 0, "message": "ok", "data": get_pipeline_definition()}
