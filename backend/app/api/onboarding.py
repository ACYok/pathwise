"""首次登录引导 API。"""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service
from app.services import onboarding as onboarding_service

router = APIRouter(prefix="/api/onboarding", tags=["首次登录引导"])
security = HTTPBearer()


@router.get("/status", response_model=ApiResponse)
def get_onboarding_status(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=onboarding_service.get_onboarding_status(db, user.id))
