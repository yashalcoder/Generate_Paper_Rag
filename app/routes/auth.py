import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.middleware.auth import CurrentUser, get_current_user
from app.models.organization import Organization, PasswordResetCode
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
    VerifyCodeRequest,
    VerifyCodeResponse,
)
from app.services.auth import (
    ACCESS_TOKEN_MINUTES,
    RESET_CODE_MINUTES,
    RESET_TOKEN_MINUTES,
    _pwd_fingerprint,
    create_access_token,
    create_reset_token,
    decode_reset_token,
    generate_code,
    hash_code,
    hash_password,
    send_reset_email,
    verify_password,
)

import hmac
import uuid
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.organization import Organization, PasswordResetCode  # adjust import path to yours

MAX_CODE_ATTEMPTS = 5
router = APIRouter(prefix="/auth", tags=["Auth"])

TRIAL_DAYS = 14
MAX_CODE_ATTEMPTS = 5


def _token_response(user_id, name: str, email: str, role: str) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(str(user_id), role, email),
        expires_in=ACCESS_TOKEN_MINUTES * 60,
        user=UserOut(id=str(user_id), name=name, email=email, role=role),
    )

# ---------------------------------------------------------------- REGISTER
@router.post("/register", response_model=TokenResponse, status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    email = data.email.lower()

    # ---- ADMIN: dummy for now, nothing stored in DB ----
    if data.role == "admin":
        # TODO: later store in an `admins` table, e.g.
        # admin = Admin(name=data.name, email=email, password_hash=hash_password(data.password))
        # db.add(admin); db.commit(); db.refresh(admin)
        # NOTE: in production, do NOT leave public admin signup open.
        return _token_response("admin", data.name, email, "admin")

    # ---- ORGANIZATION: saved in organizations table ----
    if db.query(Organization).filter(Organization.email == email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    now = datetime.now(timezone.utc)
    org = Organization(
    name=data.name,
    email=email,
    password_hash=hash_password(data.password),
    logo_url=data.logo_url,
    contact_no=data.contact_no,
    website=data.website,
    trial_started_at=now,                       # <- yahan badla
    trial_ends_at=now + timedelta(days=TRIAL_DAYS),
)
    db.add(org)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    db.refresh(org)

    return _token_response(org.id, org.name, org.email, "organization")


# ------------------------------------------------------------------- LOGIN
@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    email = data.email.lower()
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    # Dummy admin from .env
    admin_email = (os.getenv("ADMIN_EMAIL") or "").lower()
    admin_password = os.getenv("ADMIN_PASSWORD") or ""
    if admin_email and email == admin_email:
        if not secrets.compare_digest(data.password, admin_password):
            raise invalid
        return _token_response(0, "Admin", email, "admin")

    org = db.query(Organization).filter(Organization.email == email).first()
    if not org or not verify_password(data.password, org.password_hash):
        raise invalid

    return _token_response("admin", "Admin", email, "admin")    


# --------------------------------------------------------- FORGOT PASSWORD
@router.post("/forgot-password")
def forgot_password(
    data: ForgotPasswordRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    email = data.email.lower()
    org = db.query(Organization).filter(Organization.email == email).first()

    if org:
        # invalidate older codes
        db.query(PasswordResetCode).filter(
            PasswordResetCode.email == email, PasswordResetCode.used.is_(False)
        ).update({"used": True})

        code = generate_code()
        db.add(
            PasswordResetCode(
                email=email,
                code_hash=hash_code(code),
                expires_at=datetime.now(timezone.utc)
                + timedelta(minutes=RESET_CODE_MINUTES),
            )
        )
        db.commit()
        background.add_task(send_reset_email, email, code)

    # Same response either way so attackers can't discover registered emails
    return {"message": "If this email is registered, a verification code has been sent."}




@router.post("/verify-code", response_model=VerifyCodeResponse)
def verify_code(body: VerifyCodeRequest, db: Session = Depends(get_db)):
    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")
    email = body.email.lower()

    record = (
        db.query(PasswordResetCode)
        .filter(
            func.lower(PasswordResetCode.email) == email,
            PasswordResetCode.used.is_(False),
        )
        .order_by(PasswordResetCode.created_at.desc())
        .first()
    )
    if not record:
        raise invalid

    expires = record.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires or record.attempts >= MAX_CODE_ATTEMPTS:
        raise invalid

    if not hmac.compare_digest(record.code_hash, hash_code(body.code)):
        record.attempts += 1
        db.commit()  # persist the failed attempt before raising
        raise invalid

    org = db.query(Organization).filter(func.lower(Organization.email) == email).first()
    if not org:
        raise invalid

    # Code is single-use
    record.used = True
    db.commit()

    return VerifyCodeResponse(
        reset_token=create_reset_token(str(org.id), org.email, org.password_hash),
        expires_in=RESET_TOKEN_MINUTES * 60,
    )


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, db: Session = Depends(get_db)):
    payload = decode_reset_token(body.reset_token)
    bad_token = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid reset token")

    try:
        org_id = uuid.UUID(payload["sub"])
    except (ValueError, KeyError):
        raise bad_token

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org or org.email != payload.get("email"):
        raise bad_token

    # Token is tied to the current password hash, so it works only once
    if not hmac.compare_digest(payload.get("pwf", ""), _pwd_fingerprint(org.password_hash)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Reset token already used")

    if verify_password(body.new_password, org.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must differ from the old one")

    org.password_hash = hash_password(body.new_password)
    db.commit()

    return {"message": "Password changed successfully"}