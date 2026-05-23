from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import (
    ApiResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserInfoResponse,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/api/auth", tags=["认证"])
security = HTTPBearer()


@router.post("/register", response_model=ApiResponse)
def register(req: UserRegisterRequest, db: Session = Depends(get_db)):
    user = auth_service.register_user(db, req)
    return ApiResponse(data=user.model_dump())


@router.post("/login", response_model=ApiResponse)
def login(req: UserLoginRequest, db: Session = Depends(get_db)):
    token = auth_service.login_user(db, req)
    return ApiResponse(data=token.model_dump())


@router.post("/refresh", response_model=ApiResponse)
def refresh(req: RefreshTokenRequest):
    token = auth_service.refresh_access_token(req.refresh_token)
    return ApiResponse(data=token.model_dump())


@router.get("/me", response_model=ApiResponse)
def get_me(cred: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    user = auth_service.get_current_user(cred.credentials, db)
    user_info = auth_service.get_user_info(user)
    return ApiResponse(data=user_info.model_dump())
