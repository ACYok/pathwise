"""对话管理 API 路由。"""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.conversation import ConversationUpdate
from app.services import auth as auth_service
from app.services import conversation as conv_service

router = APIRouter(prefix="/api/chat/conversations", tags=["对话管理"])
security = HTTPBearer()


@router.get("")
def list_conversations(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取对话列表。"""
    user = auth_service.get_current_user(cred.credentials, db)
    conversations = conv_service.list_conversations(db, user.id)
    return ApiResponse(data=conversations)


@router.post("")
def create_conversation(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """创建新对话。"""
    user = auth_service.get_current_user(cred.credentials, db)
    conv = conv_service.create_conversation(db, user.id)
    return ApiResponse(data={
        "id": conv.id,
        "title": conv.title,
        "status": conv.status,
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
    })


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取对话详情（含历史消息）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    detail = conv_service.get_conversation(db, conversation_id, user.id)
    if not detail:
        return ApiResponse(code=404, message="对话不存在")
    return ApiResponse(data=detail)


@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: int,
    body: ConversationUpdate,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """重命名对话。"""
    user = auth_service.get_current_user(cred.credentials, db)
    ok = conv_service.update_conversation(db, conversation_id, user.id, body.title)
    if not ok:
        return ApiResponse(code=404, message="对话不存在")
    return ApiResponse(data={"status": "ok"})


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """删除对话。"""
    user = auth_service.get_current_user(cred.credentials, db)
    ok = conv_service.delete_conversation(db, conversation_id, user.id)
    if not ok:
        return ApiResponse(code=404, message="对话不存在")
    return ApiResponse(data={"status": "ok"})
