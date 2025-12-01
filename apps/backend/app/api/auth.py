from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from fastapi.responses import PlainTextResponse

from app.schemas.auth import SessionUser
from app.services import auth as auth_service
from app.core.settings import settings

router = APIRouter()
bearer_scheme = HTTPBearer(auto_error=False)


class GoogleTokenRequest(BaseModel):
    id_token: str


class DevLoginRequest(BaseModel):
    email: str | None = None
    name: str | None = None


@router.post("/google", response_model=str, response_class=PlainTextResponse)
async def exchange_google_token(payload: GoogleTokenRequest) -> str:
    user = auth_service.verify_google_token(payload.id_token)
    return auth_service.create_jwt(user)


@router.post("/dev-login", response_model=str, response_class=PlainTextResponse)
async def dev_login(payload: DevLoginRequest) -> str:
    """
    Local/dev-only login so the app works without Google OAuth.
    """
    if settings.app_env.lower() not in {"local", "dev", "development", "test"} and not settings.dev_login_enabled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Dev login disabled")
    email = payload.email or "dev@local"
    user = SessionUser(
        id=email,
        email=email,
        name=payload.name or "Dev User",
        created_at=datetime.utcnow(),
    )
    return auth_service.create_jwt(user)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> SessionUser:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing credentials")
    return auth_service.decode_jwt(credentials.credentials)
