from uuid import UUID

from sqlalchemy.orm import Session

from app.models.school import AuditLog


def record_school_audit(
    db: Session,
    actor_user_id: UUID,
    entity_type: str,
    entity_id: UUID,
    action: str,
    details: dict[str, str | int | bool | None] | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            details=details or {},
        )
    )
