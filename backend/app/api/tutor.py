"""智能辅导 API — SSE 流式对话 + 对话历史管理。"""

import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.tutor import TutorChatRequest, TutorImageRequest
from app.services import auth as auth_service
from app.services import tutor as tutor_service
from app.services.course_access import require_course_access, require_course_learning_access
from app.services.tutor_multimodal import generate_tutor_image
from app.services.tutor_guidance import get_tutor_validation_cases

router = APIRouter(prefix="/api/tutor", tags=["智能辅导"])
security = HTTPBearer()


@router.post("/stream")
async def tutor_stream(
    req: TutorChatRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, req.course_id)
    history = req.history or []

    async def event_stream():
        try:
            async for event in tutor_service.tutor_chat_stream(
                db,
                user.id,
                req.message,
                req.node_id,
                history,
                req.course_id,
                answer_mode=req.answer_mode,
                question_type=req.question_type,
                modalities=req.modalities,
                attachments=[item.model_dump() for item in req.attachments],
            ):
                yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'detail': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/image")
async def generate_image(
    req: TutorImageRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    result = await generate_tutor_image(req.prompt, width=req.width, height=req.height)
    return {"code": 0, "message": "ok", "data": result}


@router.get("/conversations")
def get_conversations(
    course_id: int = Query(..., ge=1),
    node_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    conversations = tutor_service.get_conversations(db, user.id, course_id, node_id, limit)
    return {"code": 0, "message": "ok", "data": {"conversations": conversations}}


@router.get("/cases")
def get_validation_cases(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    cases = get_tutor_validation_cases()
    return {"code": 0, "message": "ok", "data": {"cases": cases, "total": len(cases)}}


@router.delete("/conversations")
def clear_conversations(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, course_id)
    tutor_service.clear_conversations(db, user.id, course_id)
    return {"code": 0, "message": "ok", "data": None}
