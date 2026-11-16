"""画像对话 SSE 的助手回复必须可靠落库。"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.chat import chat_stream
from app.core.database import Base
from app.models.conversation import ChatMessage
from app.schemas.chat import ChatRequest


def _consume(response) -> list[str]:
    async def run():
        return [chunk async for chunk in response.body_iterator]

    return asyncio.run(run())


def _start(stream):
    async def run():
        return await chat_stream(
            ChatRequest(message="你好"),
            SimpleNamespace(credentials="token"),
            stream["db"],
        )

    return asyncio.run(run())


def test_assistant_reply_is_saved_when_generation_fails_after_done():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        async def fake_stream(db_session, user_id, history, message):
            yield {"event": "token", "data": "你"}
            yield {"event": "token", "data": "好"}
            yield {"event": "done", "data": "你好"}
            raise RuntimeError("profile save failed")

        with (
            patch(
                "app.api.chat.auth_service.get_current_user",
                return_value=SimpleNamespace(id=9),
            ),
            patch("app.api.chat.SessionLocal", return_value=db),
            patch("app.api.chat.chat_service.profile_chat_stream", new=fake_stream),
        ):
            response = _start({"db": db})
            chunks = _consume(response)

        assistant_messages = [
            message.content
            for message in db.query(ChatMessage).filter_by(role="assistant").all()
        ]

    assert "你好" in assistant_messages
    assert any("event: error" in chunk for chunk in chunks)


def test_assistant_reply_is_saved_once_on_normal_stream():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        async def fake_stream(db_session, user_id, history, message):
            yield {"event": "token", "data": "你"}
            yield {"event": "done", "data": "你好"}

        with (
            patch(
                "app.api.chat.auth_service.get_current_user",
                return_value=SimpleNamespace(id=9),
            ),
            patch("app.api.chat.SessionLocal", return_value=db),
            patch("app.api.chat.chat_service.profile_chat_stream", new=fake_stream),
        ):
            response = _start({"db": db})
            _consume(response)

        assistant_messages = [
            message.content
            for message in db.query(ChatMessage).filter_by(role="assistant").all()
        ]

    assert assistant_messages.count("你好") == 1
