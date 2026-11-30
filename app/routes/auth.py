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
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
    VerifyCodeRequest,
)
from app.services.auth import (
    ACCESS_TOKEN_MINUTES,
    RESET_CODE_MINUTES,
    create_access_token,
    generate_code,
    hash_code,
    hash_password,
    send_reset_email,
    verify_password,
)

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


# ------------------------------------------------------------- VERIFY CODE
@router.post("/verify-code", response_model=TokenResponse)
def verify_code(data: VerifyCodeRequest, db: Session = Depends(get_db)):
    email = data.email.lower()
    bad = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")

    record = (
        db.query(PasswordResetCode)
        .filter(PasswordResetCode.email == email, PasswordResetCode.used.is_(False))
        .order_by(PasswordResetCode.created_at.desc())
        .first()
    )
    if not record or record.expires_at < datetime.now(timezone.utc):
        raise bad

    if record.attempts >= MAX_CODE_ATTEMPTS:
        record.used = True
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Request a new code.")

    if not hmac.compare_digest(record.code_hash, hash_code(data.code)):
        record.attempts += 1
        db.commit()
        raise bad

    org = db.query(Organization).filter(Organization.email == email).first()
    if not org:
        raise bad

    record.used = True
    if data.new_password:
        org.password_hash = hash_password(data.new_password)
    db.commit()

    return _token_response(org.id, org.name, org.email, "organization")


# --------------------------------------------- EXAMPLE PROTECTED ENDPOINT
@router.get("/me", response_model=UserOut)
def me(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "admin":
        return UserOut(id="admin", name="Admin", email=user.email, role="admin")
    org = db.query(Organization).filter(Organization.id == user.id).first()
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return UserOut(id=str(org.id), name=org.name, email=org.email, role="organization")