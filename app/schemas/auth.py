import re
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


def _check_password(v: str) -> str:
    if len(v) < 8 or len(v) > 72:
        raise ValueError("Password must be 8 to 72 characters")
    if not re.search(r"[A-Z]", v):
        raise ValueError("Password needs at least one uppercase letter")
    if not re.search(r"[a-z]", v):
        raise ValueError("Password needs at least one lowercase letter")
    if not re.search(r"\d", v):
        raise ValueError("Password needs at least one number")
    return v


class RegisterRequest(BaseModel):
    role: Literal["organization", "admin"]
    name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    password: str
    contact_no: Optional[str] = None
    website: Optional[str] = None
    logo_url: Optional[str] = None

    @field_validator("password")
    @classmethod
    def strong_password(cls, v):
        return _check_password(v)

    @field_validator("contact_no")
    @classmethod
    def valid_phone(cls, v):
        if v and not re.fullmatch(r"\+?[0-9\s\-]{7,20}", v):
            raise ValueError("Invalid contact number")
        return v

    @field_validator("website", "logo_url")
    @classmethod
    def valid_url(cls, v):
        if v and not re.match(r"^https?://", v):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("name")
    @classmethod
    def strip_name(cls, v):
        return v.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class VerifyCodeRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

class UserOut(BaseModel):
    id: str
    name: str
    email: str
    role: str
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut

class VerifyCodeRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class VerifyCodeResponse(BaseModel):
    reset_token: str
    expires_in: int  # seconds


class ChangePasswordRequest(BaseModel):
    reset_token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def strong_password(cls, v):
        return _check_password(v)