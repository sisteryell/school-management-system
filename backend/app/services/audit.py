from uuid import UUID

from sqlalchemy.orm import Session

from app.models.auth import AuthAuditEvent


def record_auth_event(
    db: Session,
    action: str,
    actor_user_id: UUID | None,
    target_user_id: UUID | None,
    details: dict[str, str | int | bool | None] | None = None,
) -> None:
    db.add(
        AuthAuditEvent(
            action=action,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            details=details or {},
        )
    )
