import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.core.security import hash_password
from app.models.user import User, ensure_user_schema
from app.schemas.auth import UserLoginRequest, UserRegisterRequest
from app.services import auth as auth_service


def make_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_register_and_login_with_email_account():
    with make_session() as db:
        registered = auth_service.register_user(
            db,
            UserRegisterRequest(
                account=" Student@Example.COM ",
                password="secret123",
                nickname="Student",
            ),
        )
        token = auth_service.login_user(
            db,
            UserLoginRequest(account="student@example.com", password="secret123"),
        )

        user = db.get(User, registered.id)
        assert registered.email == "student@example.com"
        assert registered.phone is None
        assert user.email == "student@example.com"
        assert user.username == "student"
        assert user.nickname == "Student"
        assert token.access_token
        assert token.refresh_token


def test_register_and_login_with_phone_account():
    with make_session() as db:
        registered = auth_service.register_user(
            db,
            UserRegisterRequest(account=" 13800138000 ", password="secret123"),
        )
        token = auth_service.login_user(
            db,
            UserLoginRequest(account="13800138000", password="secret123"),
        )

        user = db.get(User, registered.id)
        assert registered.email is None
        assert registered.phone == "13800138000"
        assert user.phone == "13800138000"
        assert user.username == "user_8000"
        assert user.nickname is None
        assert token.access_token


def test_register_rejects_duplicate_email_account():
    with make_session() as db:
        auth_service.register_user(
            db,
            UserRegisterRequest(account="student@example.com", password="secret123"),
        )

        with pytest.raises(HTTPException) as exc:
            auth_service.register_user(
                db,
                UserRegisterRequest(account="STUDENT@example.com", password="secret123"),
            )

        assert exc.value.status_code == 400
        assert exc.value.detail == "该邮箱已注册"


def test_register_rejects_duplicate_phone_account():
    with make_session() as db:
        auth_service.register_user(
            db,
            UserRegisterRequest(account="13800138000", password="secret123"),
        )

        with pytest.raises(HTTPException) as exc:
            auth_service.register_user(
                db,
                UserRegisterRequest(account="13800138000", password="secret123"),
            )

        assert exc.value.status_code == 400
        assert exc.value.detail == "该手机号已注册"


def test_register_rejects_unknown_account_format():
    with make_session() as db:
        with pytest.raises(HTTPException) as exc:
            auth_service.register_user(
                db,
                UserRegisterRequest(account="not-an-email-or-phone", password="secret123"),
            )

        assert exc.value.status_code == 400
        assert exc.value.detail == "请输入有效的手机号或邮箱"


def test_login_falls_back_to_legacy_username_without_contact_account():
    with make_session() as db:
        db.add(User(
            username="student01",
            hashed_password=hash_password("secret123"),
            nickname="Legacy Student",
        ))
        db.commit()

        token = auth_service.login_user(
            db,
            UserLoginRequest(account="student01", password="secret123"),
        )

        assert token.access_token


def test_login_uses_generic_error_for_unknown_non_contact_account():
    with make_session() as db:
        with pytest.raises(HTTPException) as exc:
            auth_service.login_user(
                db,
                UserLoginRequest(account="not-an-email-or-phone", password="secret123"),
            )

        assert exc.value.status_code == 401
        assert exc.value.detail == "账号或密码错误"


def test_login_uses_generic_error_for_wrong_password():
    with make_session() as db:
        auth_service.register_user(
            db,
            UserRegisterRequest(account="student@example.com", password="secret123"),
        )

        with pytest.raises(HTTPException) as exc:
            auth_service.login_user(
                db,
                UserLoginRequest(account="student@example.com", password="wrong-password"),
            )

        assert exc.value.status_code == 401
        assert exc.value.detail == "账号或密码错误"


def test_ensure_user_schema_backfills_email_username_for_legacy_accounts():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE user (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username VARCHAR(50) UNIQUE NOT NULL,
                hashed_password VARCHAR(255) NOT NULL,
                nickname VARCHAR(50),
                avatar_url VARCHAR(500),
                is_active BOOLEAN DEFAULT 1,
                created_at DATETIME,
                updated_at DATETIME
            )
        """))
        conn.execute(
            text("INSERT INTO user (username, hashed_password, nickname, is_active) VALUES (:username, :password, :nickname, 1)"),
            {
                "username": "Legacy@Example.COM",
                "password": hash_password("secret123"),
                "nickname": "Legacy",
            },
        )

    ensure_user_schema(engine)

    with Session(engine) as db:
        token = auth_service.login_user(
            db,
            UserLoginRequest(account="legacy@example.com", password="secret123"),
        )
        user = db.get(User, 1)

    assert token.access_token
    assert user.email == "legacy@example.com"
