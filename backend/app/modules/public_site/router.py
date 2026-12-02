from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.rate_limit import enforce_rate_limit
from app.db import get_db
from app.models.auth import User, UserRole
from app.models.site_content import ContactMessageStatus
from app.schemas.site_content import (
    AnnouncementCreate,
    AnnouncementResponse,
    AnnouncementUpdate,
    ContactMessageCreate,
    ContactMessageResponse,
    ContactMessageStatusUpdate,
    EventCreate,
    EventResponse,
    EventUpdate,
    GalleryItemCreate,
    GalleryItemResponse,
    GalleryItemUpdate,
    PublicContactResponse,
)
from app.services import site_content

public_router = APIRouter(prefix="/public", tags=["public website"])
content_router = APIRouter(prefix="/site-content", tags=["website content"])
content_admin = require_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN)
PAGINATION = {"ge": 1, "le": 100}


@public_router.get("/announcements", response_model=list[AnnouncementResponse])
def public_announcements(
    limit: int = Query(default=10, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AnnouncementResponse]:
    return [
        AnnouncementResponse.model_validate(item)
        for item in site_content.list_public_announcements(db, limit, offset)
    ]


@public_router.get("/events", response_model=list[EventResponse])
def public_events(
    upcoming_only: bool = True,
    limit: int = Query(default=10, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[EventResponse]:
    return [
        EventResponse.model_validate(item)
        for item in site_content.list_public_events(db, upcoming_only, limit, offset)
    ]


@public_router.get("/gallery", response_model=list[GalleryItemResponse])
def public_gallery(
    limit: int = Query(default=24, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[GalleryItemResponse]:
    return [
        GalleryItemResponse.model_validate(item)
        for item in site_content.list_public_gallery(db, limit, offset)
    ]


@public_router.post(
    "/contact",
    response_model=PublicContactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_contact_message(
    payload: ContactMessageCreate,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> PublicContactResponse:
    enforce_rate_limit(db, request, "public-contact", 5, 600)
    site_content.submit_contact_message(db, payload)
    response.headers["Cache-Control"] = "no-store"
    return PublicContactResponse(message="Thank you. Your message has been received.")


@content_router.get("/announcements", response_model=list[AnnouncementResponse])
def manage_announcements(
    limit: int = Query(default=50, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> list[AnnouncementResponse]:
    return [
        AnnouncementResponse.model_validate(item)
        for item in site_content.list_announcements(db, limit, offset)
    ]


@content_router.post(
    "/announcements",
    response_model=AnnouncementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_announcement(
    payload: AnnouncementCreate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> AnnouncementResponse:
    return AnnouncementResponse.model_validate(
        site_content.create_announcement(db, payload, actor)
    )


@content_router.patch("/announcements/{item_id}", response_model=AnnouncementResponse)
def update_announcement(
    item_id: UUID,
    payload: AnnouncementUpdate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> AnnouncementResponse:
    return AnnouncementResponse.model_validate(
        site_content.update_announcement(db, item_id, payload, actor)
    )


@content_router.get("/events", response_model=list[EventResponse])
def manage_events(
    limit: int = Query(default=50, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> list[EventResponse]:
    return [
        EventResponse.model_validate(item)
        for item in site_content.list_events(db, limit, offset)
    ]


@content_router.post("/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> EventResponse:
    return EventResponse.model_validate(site_content.create_event(db, payload, actor))


@content_router.patch("/events/{item_id}", response_model=EventResponse)
def update_event(
    item_id: UUID,
    payload: EventUpdate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> EventResponse:
    return EventResponse.model_validate(site_content.update_event(db, item_id, payload, actor))


@content_router.get("/gallery", response_model=list[GalleryItemResponse])
def manage_gallery(
    limit: int = Query(default=100, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> list[GalleryItemResponse]:
    return [
        GalleryItemResponse.model_validate(item)
        for item in site_content.list_gallery_items(db, limit, offset)
    ]


@content_router.post(
    "/gallery",
    response_model=GalleryItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_gallery_item(
    payload: GalleryItemCreate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> GalleryItemResponse:
    return GalleryItemResponse.model_validate(
        site_content.create_gallery_item(db, payload, actor)
    )


@content_router.patch("/gallery/{item_id}", response_model=GalleryItemResponse)
def update_gallery_item(
    item_id: UUID,
    payload: GalleryItemUpdate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> GalleryItemResponse:
    return GalleryItemResponse.model_validate(
        site_content.update_gallery_item(db, item_id, payload, actor)
    )


@content_router.get("/contact-messages", response_model=list[ContactMessageResponse])
def manage_contact_messages(
    message_status: ContactMessageStatus | None = None,
    limit: int = Query(default=50, **PAGINATION),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> list[ContactMessageResponse]:
    return [
        ContactMessageResponse.model_validate(item)
        for item in site_content.list_contact_messages(db, message_status, limit, offset)
    ]


@content_router.patch(
    "/contact-messages/{message_id}",
    response_model=ContactMessageResponse,
)
def update_contact_message(
    message_id: UUID,
    payload: ContactMessageStatusUpdate,
    actor: User = Depends(content_admin),
    db: Session = Depends(get_db),
) -> ContactMessageResponse:
    return ContactMessageResponse.model_validate(
        site_content.update_contact_message_status(
            db, message_id, ContactMessageStatus(payload.status), actor
        )
    )
