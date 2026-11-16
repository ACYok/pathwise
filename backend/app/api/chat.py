import json
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.schemas.chat import ChatRequest
from app.services import auth as auth_service
from app.services import chat as chat_service
from app.services import conversation as conv_service

router = APIRouter(prefix="/api/chat", tags=["对话"])
security = HTTPBearer()
logger = logging.getLogger(__name__)


@router.post("/stream")
async def chat_stream(
    req: ChatRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    user_id = user.id
    history = req.history or []

    # 创建或获取对话（在请求 session 中）
    conversation_id = req.conversation_id
    if not conversation_id:
        conv = conv_service.create_conversation(db, user_id)
        conversation_id = conv.id

    # 保存用户消息
    conv_service.save_message(db, conversation_id, "user", req.message)
    conv_service.generate_title(db, conversation_id, req.message)
    db.commit()

    async def event_stream():
        # 使用独立 session 处理流式响应后的数据库操作
        stream_db = SessionLocal()
        full_reply = ""
        reply_saved = False

        def persist_reply() -> None:
            nonlocal reply_saved
            if reply_saved or not full_reply:
                return
            conv_service.save_message(stream_db, conversation_id, "assistant", full_reply)
            reply_saved = True

        try:
            profile_data = None

            # 首先发送 conversation_id
            yield f"event: conversation_id\ndata: {json.dumps({'id': conversation_id}, ensure_ascii=False)}\n\n"

            async for event in chat_service.profile_chat_stream(
                stream_db, user_id, history, req.message
            ):
                if event["event"] == "token":
                    full_reply += event["data"]
                elif event["event"] == "done":
                    full_reply = event["data"]
                    persist_reply()
                elif event["event"] == "profile":
                    profile_data = event["data"]

                yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"

            # 画像生成后更新对话状态
            if profile_data:
                from app.models.conversation import ChatConversation
                conv = stream_db.get(ChatConversation, conversation_id)
                if conv:
                    conv.status = "profile_generated"
                    conv.profile_id = profile_data.get("id")

            stream_db.commit()

        except Exception as e:
            stream_db.rollback()
            try:
                persist_reply()
            except Exception:
                stream_db.rollback()
                logger.exception("Failed to persist assistant reply after stream error")
            yield f"event: error\ndata: {json.dumps({'detail': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            try:
                persist_reply()
            except Exception:
                stream_db.rollback()
                logger.exception("Failed to persist assistant reply on stream close")
            stream_db.close()

    return StreamingResponse(event_stream(), media_type="text/event-stream")
