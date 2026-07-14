from pydantic import BaseModel, Field


class UserRegisterRequest(BaseModel):
    account: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=6, max_length=100)
    nickname: str | None = None


class UserLoginRequest(BaseModel):
    account: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserInfoResponse(BaseModel):
    id: int
    username: str
    email: str | None
    phone: str | None
    nickname: str | None
    avatar_url: str | None
    created_at: str


class ApiResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: dict | list | None = None
