import jwt
from fastapi import HTTPException, status
from datetime import datetime, timedelta
from google.oauth2 import id_token  # type: ignore
from google.auth.transport import requests  # type: ignore

from app.core.settings import settings
from app.schemas.auth import SessionUser


def verify_google_token(token: str) -> SessionUser:
    try:
        payload = id_token.verify_oauth2_token(token, requests.Request(), settings.google_client_id)
    except Exception as exc:  # pragma: no cover - depends on external SDK
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google token") from exc

    return SessionUser(
        id=str(payload.get("sub")),
        email=payload.get("email"),
        name=payload.get("name"),
        picture=payload.get("picture"),
        created_at=datetime.utcnow(),
    )


def create_jwt(user: SessionUser) -> str:
    payload = {"sub": user.id, "email": user.email, "exp": datetime.utcnow() + timedelta(days=7)}
    return jwt.encode(payload, settings.auth_secret, algorithm="HS256")


def decode_jwt(token: str) -> SessionUser:
    try:
        payload = jwt.decode(token, settings.auth_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:  # pragma: no cover - simple passthrough
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    return SessionUser(id=payload["sub"], email=payload["email"])
