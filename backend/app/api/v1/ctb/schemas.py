from __future__ import annotations

from pydantic import BaseModel, Field


class LoginBody(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=200)


class ClosingBody(BaseModel):
    period: str
    auto_accept: bool = False


class ReviewBody(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)
    remember: bool = True


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    period: str | None = None
    session_id: str | None = None


class SessionBody(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class SettingsBody(BaseModel):
    chat_daily_tokens: int | None = Field(default=None, ge=0)
    chat_weekly_tokens: int | None = Field(default=None, ge=0)


class EntryActionBody(BaseModel):
    category: str | None = None
