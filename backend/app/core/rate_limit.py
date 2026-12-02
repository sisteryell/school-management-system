import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, status
from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.auth import RateLimitBucket


def enforce_rate_limit(
    db: Session,
    request: Request,
    scope: str,
    limit: int,
    window_seconds: int,
    identity: str | None = None,
) -> None:
    host = request.client.host if request.client else "unknown"
    client_key = f"{host}:{identity}" if identity else host
    key_hash = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        client_key.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    now = datetime.now(timezone.utc)
    reset_before = now - timedelta(seconds=window_seconds)
    insert = (
        postgresql_insert(RateLimitBucket)
        if db.bind and db.bind.dialect.name == "postgresql"
        else sqlite_insert(RateLimitBucket)
    )
    statement = insert.values(
        scope=scope,
        client_key_hash=key_hash,
        window_started_at=now,
        request_count=1,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[RateLimitBucket.scope, RateLimitBucket.client_key_hash],
        set_={
            "window_started_at": case(
                (RateLimitBucket.window_started_at <= reset_before, now),
                else_=RateLimitBucket.window_started_at,
            ),
            "request_count": case(
                (RateLimitBucket.window_started_at <= reset_before, 1),
                else_=RateLimitBucket.request_count + 1,
            ),
        },
    ).returning(RateLimitBucket.request_count)

    count = db.execute(statement).scalar_one()
    db.commit()
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(window_seconds)},
        )
