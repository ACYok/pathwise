import re

from fastapi import HTTPException
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import TokenResponse, UserInfoResponse, UserLoginRequest, UserRegisterRequest

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


def register_user(db: Session, req: UserRegisterRequest) -> UserInfoResponse:
    account_type, account = _normalize_account(req.account)
    column = User.email if account_type == "email" else User.phone
    existing = db.execute(select(User).where(column == account)).scalar_one_or_none()
    if existing:
        detail = "该邮箱已注册" if account_type == "email" else "该手机号已注册"
        raise HTTPException(status_code=400, detail=detail)

    username = _generate_username(db, account_type, account)
    user = User(
        username=username,
        email=account if account_type == "email" else None,
        phone=account if account_type == "phone" else None,
        hashed_password=hash_password(req.password),
        nickname=req.nickname,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_to_response(user)


def login_user(db: Session, req: UserLoginRequest) -> TokenResponse:
    try:
        account_type, account = _normalize_account(req.account)
    except HTTPException:
        account_type, account = "legacy_username", (req.account or "").strip()

    if account_type == "email":
        column = User.email
        user = db.execute(select(User).where(column == account)).scalar_one_or_none()
    elif account_type == "phone":
        column = User.phone
        user = db.execute(select(User).where(column == account)).scalar_one_or_none()
    else:
        user = db.execute(
            select(User).where(
                User.username == account,
                User.email.is_(None),
                User.phone.is_(None),
            )
        ).scalar_one_or_none()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被禁用")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


def refresh_access_token(token_str: str) -> TokenResponse:
    try:
        payload = decode_token(token_str)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="无效的刷新令牌")
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="令牌无效或已过期")

    return TokenResponse(
        access_token=create_access_token(user_id),
        refresh_token=create_refresh_token(user_id),
    )


def get_current_user(token_str: str, db: Session) -> User:
    try:
        payload = decode_token(token_str)
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="无效的访问令牌")
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="令牌无效或已过期")

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="用户不存在或已被禁用")
    return user


def get_user_info(user: User) -> UserInfoResponse:
    return _user_to_response(user)


def _user_to_response(user: User) -> UserInfoResponse:
    return UserInfoResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        phone=user.phone,
        nickname=user.nickname,
        avatar_url=user.avatar_url,
        created_at=user.created_at.isoformat() if user.created_at else "",
    )


def _normalize_account(account: str) -> tuple[str, str]:
    normalized = (account or "").strip()
    if EMAIL_RE.match(normalized):
        return "email", normalized.lower()
    if PHONE_RE.match(normalized):
        return "phone", normalized
    raise HTTPException(status_code=400, detail="请输入有效的手机号或邮箱")


def _generate_username(db: Session, account_type: str, account: str) -> str:
    if account_type == "email":
        base = account.split("@", 1)[0]
    else:
        base = f"user_{account[-4:]}"
    base = re.sub(r"[^A-Za-z0-9_]", "_", base).strip("_")[:40] or "user"
    candidate = base
    suffix = 1
    while db.execute(select(User).where(User.username == candidate)).scalar_one_or_none():
        suffix += 1
        candidate = f"{base[: max(1, 49 - len(str(suffix)))]}{suffix}"
    return candidate
