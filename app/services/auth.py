import hashlib
import hmac
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import bcrypt
import jwt
from fastapi import HTTPException, status

JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is missing from environment variables")

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))
RESET_CODE_MINUTES = 10
RESET_TOKEN_MINUTES = 10

# ---------- passwords ----------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


# ---------- JWT ----------
def create_access_token(user_id: str, role: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")


# ---------- reset code ----------
def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(code: str) -> str:
    return hmac.new(JWT_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()

def send_reset_email(to_email: str, code: str) -> None:
    host = os.getenv("SMTP_HOST")
    user = os.getenv("SMTP_USER")
    password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "")
    port = int(os.getenv("SMTP_PORT", "587"))

    if not host or not user or not password:
        print(f"[DEV] Password reset code for {to_email}: {code}")
        return

    msg = EmailMessage()
    msg["Subject"] = "Your password reset code"
    msg["From"] = os.getenv("SMTP_FROM") or user
    msg["To"] = to_email
    msg.set_content(
        f"Your verification code is {code}.\n"
        f"It expires in {RESET_CODE_MINUTES} minutes. "
        "If you did not request this, ignore this email."
    )

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as s:
                s.login(user, password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                s.login(user, password)
                s.send_message(msg)
        print(f"[OK] Reset email sent to {to_email}")
    except smtplib.SMTPAuthenticationError:
        print("[ERROR] SMTP login failed: use a Gmail App Password, not your normal password")
        print(f"[DEV] Password reset code for {to_email}: {code}")
    except Exception as exc:
        print(f"[ERROR] Failed to send reset email: {exc!r}")
        print(f"[DEV] Password reset code for {to_email}: {code}")




def _pwd_fingerprint(password_hash: str) -> str:
    # Ties the reset token to the current password, so it dies once the password changes
    return hmac.new(JWT_SECRET.encode(), password_hash.encode(), hashlib.sha256).hexdigest()[:16]


def create_reset_token(user_id: str, email: str, password_hash: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "purpose": "password_reset",
        "pwf": _pwd_fingerprint(password_hash),
        "iat": now,
        "exp": now + timedelta(minutes=RESET_TOKEN_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_reset_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Reset session expired, request a new code")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid reset token")
    if payload.get("purpose") != "password_reset":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid reset token")
    return payload
