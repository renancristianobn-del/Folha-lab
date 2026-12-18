"""Pydantic v2 request and response schemas for FolhaLab authentication."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    """Input payload for new user registration."""

    name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("O nome deve conter ao menos 2 caracteres.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not re.search(r"[A-Z]", value):
            raise ValueError("A senha deve conter ao menos uma letra maiuscula.")
        if not re.search(r"[a-z]", value):
            raise ValueError("A senha deve conter ao menos uma letra minuscula.")
        if not re.search(r"\d", value):
            raise ValueError("A senha deve conter ao menos um numero.")
        return value


class LoginRequest(BaseModel):
    """Input payload for email + password authentication."""

    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserPublicResponse(BaseModel):
    """Safe user projection (never exposes password hashes)."""

    id: uuid.UUID
    name: str
    email: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AuthResponse(BaseModel):
    """Authentication response metadata (tokens are delivered via HttpOnly cookies)."""

    user: UserPublicResponse
    session_id: uuid.UUID
    token_type: str = "bearer"
    expires_at: datetime


class SessionSummaryResponse(BaseModel):
    """Active session metadata returned to the authenticated user."""

    id: uuid.UUID
    user_agent: str | None = None
    ip_address: str | None = None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    is_current: bool = False


class MessageResponse(BaseModel):
    """Simple structured confirmation message."""

    message: str
