import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    hash_reset_token,
    new_reset_token,
    verify_password_or_dummy,
)
from app.db import get_db
from app.models.auth import (
    PasswordResetToken,
    RefreshSession,
    RevokedAccessToken,
    User,
)
from app.schemas.auth import (
    AuthUser,
    CsrfResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    ResetPasswordRequest,
    TokenResponse,
)
from app.services.audit import record_auth_event
from app.services.email import send_password_reset_email

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
REFRESH_COOKIE = "school_refresh"
CSRF_COOKIE = "school_csrf"
REFRESH_PATH = "/api/v1/auth"
RESET_TOKEN_TTL_MINUTES = 30


def _cookie_options() -> dict[str, str | bool]:
    production = settings.environment == "production"
    return {
        "secure": production,
        "httponly": True,
        "samesite": "none" if production else "lax",
    }


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    options = _cookie_options()
    max_age = settings.refresh_token_expire_days * 24 * 60 * 60
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=max_age,
        path=REFRESH_PATH,
        **options,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=max_age,
        path=REFRESH_PATH,
        secure=bool(options["secure"]),
        httponly=False,
        samesite=str(options["samesite"]),
    )


def _clear_auth_cookies(response: Response) -> None:
    options = _cookie_options()
    response.delete_cookie(
        REFRESH_COOKIE,
        path=REFRESH_PATH,
        secure=bool(options["secure"]),
        httponly=True,
        samesite=str(options["samesite"]),
    )
    response.delete_cookie(
        CSRF_COOKIE,
        path=REFRESH_PATH,
        secure=bool(options["secure"]),
        httponly=False,
        samesite=str(options["samesite"]),
    )


def _require_csrf(request: Request) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE, "")
    header_token = request.headers.get("X-CSRF-Token", "")
    origin = request.headers.get("Origin", "").rstrip("/")
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
        or origin not in settings.allowed_frontend_origins
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )


@router.get("/csrf", response_model=CsrfResponse)
def csrf_token(request: Request, response: Response) -> CsrfResponse:
    origin = request.headers.get("Origin", "").rstrip("/")
    if origin not in settings.allowed_frontend_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid request origin")
    token = secrets.token_urlsafe(32)
    options = _cookie_options()
    response.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path=REFRESH_PATH,
        secure=bool(options["secure"]),
        httponly=False,
        samesite=str(options["samesite"]),
    )
    return CsrfResponse(csrf_token=token)


def _new_refresh_session(
    user_id: UUID,
    token: str,
    token_version: int,
    family_id: UUID | None = None,
) -> RefreshSession:
    return RefreshSession(
        user_id=user_id,
        family_id=family_id or uuid4(),
        token_hash=hash_refresh_token(token),
        token_version=token_version,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    enforce_rate_limit(db, request, "login-ip", 10, 600)
    enforce_rate_limit(db, request, "login-account", 5, 600, payload.email)

    user = db.scalar(select(User).where(User.email == payload.email))
    if (
        not verify_password_or_dummy(payload.password, user)
        or user is None
        or not user.is_active
        or not user.is_verified
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    refresh_token = create_refresh_token()
    db.add(_new_refresh_session(user.id, refresh_token, user.token_version))
    db.commit()
    csrf_token = secrets.token_urlsafe(32)
    _set_auth_cookies(response, refresh_token, csrf_token)
    access_token, expires_in = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=AuthUser.model_validate(user),
        csrf_token=csrf_token,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _require_csrf(request)
    enforce_rate_limit(db, request, "refresh-ip", 30, 60)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired",
        )

    now = datetime.now(timezone.utc)
    old_session = db.scalar(
        select(RefreshSession)
        .where(RefreshSession.token_hash == hash_refresh_token(token))
        .with_for_update()
    )
    if old_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired",
        )
    if old_session.revoked_at is not None:
        revoked_at = old_session.revoked_at
        if revoked_at.tzinfo is None:
            revoked_at = revoked_at.replace(tzinfo=timezone.utc)
        if now - revoked_at > timedelta(seconds=30):
            db.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == old_session.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            db.commit()
            logger.warning(
                "Refresh-token reuse detected outside grace window for user %s",
                old_session.user_id,
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired",
        )
    expires_at = old_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired",
        )

    user = db.scalar(select(User).where(User.id == old_session.user_id))
    if user is None or not user.is_active or old_session.token_version != user.token_version:
        old_session.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired",
        )

    new_token = create_refresh_token()
    new_session = _new_refresh_session(
        user.id,
        new_token,
        user.token_version,
        old_session.family_id,
    )
    db.add(new_session)
    db.flush()
    old_session.revoked_at = now
    old_session.replaced_by_id = new_session.id
    db.commit()

    csrf_token = secrets.token_urlsafe(32)
    _set_auth_cookies(response, new_token, csrf_token)
    access_token, expires_in = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=AuthUser.model_validate(user),
        csrf_token=csrf_token,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    _require_csrf(request)
    enforce_rate_limit(db, request, "logout-ip", 30, 60)
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    if refresh_token:
        db.execute(
            update(RefreshSession)
            .where(
                RefreshSession.token_hash == hash_refresh_token(refresh_token),
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )
    authorization = request.headers.get("Authorization", "")
    scheme, _, access_token = authorization.partition(" ")
    if scheme.lower() == "bearer" and access_token:
        try:
            claims = decode_access_token(access_token)
        except (jwt.InvalidTokenError, ValueError):
            claims = None
        if claims:
            exists = db.scalar(
                select(RevokedAccessToken.id).where(RevokedAccessToken.token_id == claims.token_id)
            )
            if not exists:
                db.add(
                    RevokedAccessToken(
                        token_id=claims.token_id,
                        expires_at=claims.expires_at,
                    )
                )
    db.commit()
    _clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/forgot-password", response_model=MessageResponse, status_code=202)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    enforce_rate_limit(db, request, "forgot-password-ip", 3, 3600)
    enforce_rate_limit(db, request, "forgot-password-email", 2, 3600, payload.email)
    if not settings.smtp_host or not settings.smtp_from_email:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset delivery is not configured",
        )

    user = db.scalar(select(User).where(User.email == payload.email, User.is_active.is_(True)))
    raw_token = new_reset_token() if user else None
    if user and raw_token:
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=datetime.now(timezone.utc))
        )
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_reset_token(raw_token),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
            )
        )
        db.commit()

    try:
        send_password_reset_email(payload.email, raw_token)
    except (RuntimeError, OSError, smtplib.SMTPException):
        logger.exception("Password reset request could not be delivered")
        if user:
            db.execute(
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.user_id == user.id,
                    PasswordResetToken.used_at.is_(None),
                )
                .values(used_at=datetime.now(timezone.utc))
            )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset delivery is temporarily unavailable",
        ) from None

    return MessageResponse(
        message=("If an active account matches that email, reset instructions were sent.")
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    enforce_rate_limit(db, request, "reset-password-ip", 5, 3600)
    now = datetime.now(timezone.utc)
    reset_record = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_reset_token(payload.token))
        .with_for_update()
    )
    reset_expires_at = reset_record.expires_at if reset_record else now
    if reset_expires_at.tzinfo is None:
        reset_expires_at = reset_expires_at.replace(tzinfo=timezone.utc)
    if reset_record is None or reset_record.used_at is not None or reset_expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid or expired",
        )

    user = db.scalar(select(User).where(User.id == reset_record.user_id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid or expired",
        )

    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    reset_record.used_at = now
    db.execute(
        update(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_auth_event(db, "auth.password_reset", None, user.id)
    db.commit()
    return MessageResponse(message="Password reset successfully. Please sign in again.")


@router.get("/me", response_model=AuthUser)
def current_user(user: User = Depends(get_current_user)) -> AuthUser:
    return AuthUser.model_validate(user)
