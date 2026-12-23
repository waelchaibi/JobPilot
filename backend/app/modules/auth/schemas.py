from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)


class AuthStatus(BaseModel):
    auth_required: bool
    authenticated: bool
    username: str | None = None
