from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.site_content import (
    Announcement,
    ContactMessage,
    ContactMessageStatus,
    GalleryItem,
    SchoolEvent,
)
from app.schemas.site_content import (
    AnnouncementCreate,
    AnnouncementUpdate,
    ContactMessageCreate,
    EventCreate,
    EventUpdate,
    GalleryItemCreate,
    GalleryItemUpdate,
)
from app.services.school_audit import record_school_audit


def _integrity_error(db: Session, error: IntegrityError, entity: str) -> None:
    db.rollback()
    if "slug" in str(error.orig).casefold():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A {entity} with this slug already exists",
        ) from None
    raise error


def _flush_content(db: Session, entity: str) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        _integrity_error(db, error, entity)


def _commit_content(db: Session, entity: str) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        _integrity_error(db, error, entity)


def _mark_published(item: Announcement | SchoolEvent | GalleryItem) -> None:
    if item.is_published and item.published_at is None:
        item.published_at = datetime.now(timezone.utc)


def list_public_announcements(db: Session, limit: int, offset: int) -> list[Announcement]:
    now = datetime.now(timezone.utc)
    return list(
        db.scalars(
            select(Announcement)
            .where(
                Announcement.is_published.is_(True),
                Announcement.published_at <= now,
            )
            .order_by(Announcement.published_at.desc(), Announcement.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def list_public_events(
    db: Session, upcoming_only: bool, limit: int, offset: int
) -> list[SchoolEvent]:
    now = datetime.now(timezone.utc)
    statement = select(SchoolEvent).where(
        SchoolEvent.is_published.is_(True),
        SchoolEvent.published_at <= now,
    )
    if upcoming_only:
        statement = statement.where(SchoolEvent.starts_at >= now)
    return list(
        db.scalars(
            statement.order_by(SchoolEvent.starts_at, SchoolEvent.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def list_public_gallery(db: Session, limit: int, offset: int) -> list[GalleryItem]:
    now = datetime.now(timezone.utc)
    return list(
        db.scalars(
            select(GalleryItem)
            .where(
                GalleryItem.is_published.is_(True),
                GalleryItem.published_at <= now,
            )
            .order_by(GalleryItem.display_order, GalleryItem.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def submit_contact_message(db: Session, payload: ContactMessageCreate) -> ContactMessage:
    message = ContactMessage(**payload.model_dump())
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def list_announcements(db: Session, limit: int, offset: int) -> list[Announcement]:
    return list(
        db.scalars(
            select(Announcement)
            .order_by(Announcement.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def create_announcement(
    db: Session, payload: AnnouncementCreate, actor: User
) -> Announcement:
    item = Announcement(**payload.model_dump(), created_by=actor.id)
    _mark_published(item)
    db.add(item)
    _flush_content(db, "announcement")
    record_school_audit(db, actor.id, "announcement", item.id, "created")
    _commit_content(db, "announcement")
    db.refresh(item)
    return item


def update_announcement(
    db: Session, item_id: UUID, payload: AnnouncementUpdate, actor: User
) -> Announcement:
    item = db.scalar(
        select(Announcement).where(Announcement.id == item_id).with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(item, field, value)
    _mark_published(item)
    record_school_audit(
        db, actor.id, "announcement", item.id, "updated", {"changed_fields": len(changes)}
    )
    _commit_content(db, "announcement")
    db.refresh(item)
    return item


def list_events(db: Session, limit: int, offset: int) -> list[SchoolEvent]:
    return list(
        db.scalars(
            select(SchoolEvent)
            .order_by(SchoolEvent.starts_at, SchoolEvent.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def create_event(db: Session, payload: EventCreate, actor: User) -> SchoolEvent:
    item = SchoolEvent(**payload.model_dump(), created_by=actor.id)
    _mark_published(item)
    db.add(item)
    _flush_content(db, "event")
    record_school_audit(db, actor.id, "school_event", item.id, "created")
    _commit_content(db, "event")
    db.refresh(item)
    return item


def update_event(
    db: Session, item_id: UUID, payload: EventUpdate, actor: User
) -> SchoolEvent:
    item = db.scalar(select(SchoolEvent).where(SchoolEvent.id == item_id).with_for_update())
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    changes = payload.model_dump(exclude_unset=True)
    starts_at = changes.get("starts_at", item.starts_at)
    ends_at = changes.get("ends_at", item.ends_at)
    if ends_at is not None and ends_at < starts_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Event end must be after its start",
        )
    for field, value in changes.items():
        setattr(item, field, value)
    _mark_published(item)
    record_school_audit(db, actor.id, "school_event", item.id, "updated")
    _commit_content(db, "event")
    db.refresh(item)
    return item


def list_gallery_items(db: Session, limit: int, offset: int) -> list[GalleryItem]:
    return list(
        db.scalars(
            select(GalleryItem)
            .order_by(GalleryItem.display_order, GalleryItem.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def create_gallery_item(
    db: Session, payload: GalleryItemCreate, actor: User
) -> GalleryItem:
    item = GalleryItem(**payload.model_dump(), created_by=actor.id)
    _mark_published(item)
    db.add(item)
    _flush_content(db, "gallery item")
    record_school_audit(db, actor.id, "gallery_item", item.id, "created")
    _commit_content(db, "gallery item")
    db.refresh(item)
    return item


def update_gallery_item(
    db: Session, item_id: UUID, payload: GalleryItemUpdate, actor: User
) -> GalleryItem:
    item = db.scalar(select(GalleryItem).where(GalleryItem.id == item_id).with_for_update())
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gallery item not found")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(item, field, value)
    _mark_published(item)
    record_school_audit(
        db, actor.id, "gallery_item", item.id, "updated", {"changed_fields": len(changes)}
    )
    _commit_content(db, "gallery item")
    db.refresh(item)
    return item


def list_contact_messages(
    db: Session, message_status: ContactMessageStatus | None, limit: int, offset: int
) -> list[ContactMessage]:
    statement = select(ContactMessage)
    if message_status is not None:
        statement = statement.where(ContactMessage.status == message_status.value)
    return list(
        db.scalars(
            statement.order_by(ContactMessage.created_at.desc()).limit(limit).offset(offset)
        ).all()
    )


def update_contact_message_status(
    db: Session,
    message_id: UUID,
    message_status: ContactMessageStatus,
    actor: User,
) -> ContactMessage:
    message = db.scalar(
        select(ContactMessage).where(ContactMessage.id == message_id).with_for_update()
    )
    if message is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Contact message not found"
        )
    message.status = message_status.value
    record_school_audit(db, actor.id, "contact_message", message.id, "status_updated")
    db.commit()
    db.refresh(message)
    return message
