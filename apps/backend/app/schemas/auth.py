from datetime import datetime
from pydantic import BaseModel, EmailStr


class TokenPayload(BaseModel):
    sub: str
    exp: int


class SessionUser(BaseModel):
    id: str
    email: str
    name: str | None = None
    picture: str | None = None
    created_at: datetime | None = None
