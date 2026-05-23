import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.chat import ChatRequest
from app.services import auth as auth_service
from app.services import chat as chat_service

router = APIRouter(prefix="/api/chat", tags=["对话"])
security = HTTPBearer()


@router.post("/stream")
async def chat_stream(
    req: ChatRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    history = req.history or []

    async def event_stream():
        try:
            async for event in chat_service.profile_chat_stream(
                db, user.id, history, req.message
            ):
                yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'detail': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
