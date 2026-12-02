import re
from datetime import datetime
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _clean_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("This field is required")
    return cleaned


def _clean_slug(value: str) -> str:
    cleaned = re.sub(r"[\s_]+", "-", value.strip().lower())
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", cleaned):
        raise ValueError("Slug may contain lowercase letters, numbers, and hyphens")
    return cleaned


def _validate_image_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned
    parsed = urlsplit(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Image URL must use HTTPS or be a same-site path")
    return cleaned


def _reject_null_update_values(model: BaseModel, fields: tuple[str, ...]) -> None:
    for field in fields:
        if field in model.model_fields_set and getattr(model, field) is None:
            raise ValueError(f"{field} cannot be null")


class SiteContentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    slug: str = Field(min_length=1, max_length=180)
    summary: str | None = Field(default=None, max_length=400)
    body: str = Field(min_length=1, max_length=12000)
    is_published: bool = False

    @field_validator("title", "body")
    @classmethod
    def clean_required(cls, value: str) -> str:
        return _clean_required(value)

    @field_validator("slug")
    @classmethod
    def clean_slug(cls, value: str) -> str:
        return _clean_slug(value)

    @field_validator("summary")
    @classmethod
    def clean_summary(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class AnnouncementUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    slug: str | None = Field(default=None, min_length=1, max_length=180)
    summary: str | None = Field(default=None, max_length=400)
    body: str | None = Field(default=None, min_length=1, max_length=12000)
    is_published: bool | None = None

    @field_validator("title", "body")
    @classmethod
    def clean_required(cls, value: str | None) -> str | None:
        return _clean_required(value) if value is not None else None

    @field_validator("slug")
    @classmethod
    def clean_slug(cls, value: str | None) -> str | None:
        return _clean_slug(value) if value is not None else None

    @field_validator("summary")
    @classmethod
    def clean_summary(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def require_changes(self) -> "AnnouncementUpdate":
        _reject_null_update_values(self, ("title", "slug", "body", "is_published"))
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        return self


class AnnouncementResponse(SiteContentSchema):
    id: UUID
    title: str
    slug: str
    summary: str | None
    body: str
    is_published: bool
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    slug: str = Field(min_length=1, max_length=180)
    description: str = Field(min_length=1, max_length=12000)
    starts_at: datetime
    ends_at: datetime | None = None
    location: str | None = Field(default=None, max_length=240)
    image_url: str | None = Field(default=None, max_length=2048)
    is_published: bool = False

    @field_validator("title", "description")
    @classmethod
    def clean_required(cls, value: str) -> str:
        return _clean_required(value)

    @field_validator("slug")
    @classmethod
    def clean_slug(cls, value: str) -> str:
        return _clean_slug(value)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Event dates must include a timezone")
        return value

    @field_validator("location")
    @classmethod
    def clean_location(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value: str | None) -> str | None:
        return _validate_image_url(value)

    @model_validator(mode="after")
    def validate_dates(self) -> "EventCreate":
        if self.ends_at is not None and self.ends_at < self.starts_at:
            raise ValueError("Event end must be after its start")
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    slug: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = Field(default=None, min_length=1, max_length=12000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    location: str | None = Field(default=None, max_length=240)
    image_url: str | None = Field(default=None, max_length=2048)
    is_published: bool | None = None

    @field_validator("title", "description")
    @classmethod
    def clean_required(cls, value: str | None) -> str | None:
        return _clean_required(value) if value is not None else None

    @field_validator("slug")
    @classmethod
    def clean_slug(cls, value: str | None) -> str | None:
        return _clean_slug(value) if value is not None else None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Event dates must include a timezone")
        return value

    @field_validator("location")
    @classmethod
    def clean_location(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value: str | None) -> str | None:
        return _validate_image_url(value)

    @model_validator(mode="after")
    def validate_changes(self) -> "EventUpdate":
        _reject_null_update_values(
            self, ("title", "slug", "description", "starts_at", "is_published")
        )
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.ends_at < self.starts_at
        ):
            raise ValueError("Event end must be after its start")
        return self


class EventResponse(SiteContentSchema):
    id: UUID
    title: str
    slug: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    location: str | None
    image_url: str | None
    is_published: bool
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class GalleryItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    caption: str | None = Field(default=None, max_length=500)
    image_url: str = Field(min_length=1, max_length=2048)
    image_alt: str = Field(min_length=1, max_length=240)
    display_order: int = Field(default=0, ge=0)
    is_published: bool = False

    @field_validator("title", "image_alt")
    @classmethod
    def clean_required(cls, value: str) -> str:
        return _clean_required(value)

    @field_validator("caption")
    @classmethod
    def clean_caption(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value: str) -> str:
        return _validate_image_url(value) or ""


class GalleryItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    caption: str | None = Field(default=None, max_length=500)
    image_url: str | None = Field(default=None, min_length=1, max_length=2048)
    image_alt: str | None = Field(default=None, min_length=1, max_length=240)
    display_order: int | None = Field(default=None, ge=0)
    is_published: bool | None = None

    @field_validator("title", "image_alt")
    @classmethod
    def clean_required(cls, value: str | None) -> str | None:
        return _clean_required(value) if value is not None else None

    @field_validator("caption")
    @classmethod
    def clean_caption(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value: str | None) -> str | None:
        return _validate_image_url(value)

    @model_validator(mode="after")
    def require_changes(self) -> "GalleryItemUpdate":
        _reject_null_update_values(
            self, ("title", "image_url", "image_alt", "display_order", "is_published")
        )
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        return self


class GalleryItemResponse(SiteContentSchema):
    id: UUID
    title: str
    caption: str | None
    image_url: str
    image_alt: str
    display_order: int
    is_published: bool
    published_at: datetime | None
    created_at: datetime


class ContactMessageCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=320)
    phone: str | None = Field(default=None, max_length=32)
    subject: str = Field(min_length=1, max_length=180)
    message: str = Field(min_length=1, max_length=5000)

    @field_validator("name", "subject", "message")
    @classmethod
    def clean_required(cls, value: str) -> str:
        return _clean_required(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        local, separator, domain = email.partition("@")
        if (
            not separator
            or not local
            or "." not in domain
            or domain.startswith(".")
            or domain.endswith(".")
            or any(character.isspace() for character in email)
        ):
            raise ValueError("Enter a valid email address")
        return email

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class ContactMessageStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(NEW|READ|CLOSED)$")


class ContactMessageResponse(SiteContentSchema):
    id: UUID
    name: str
    email: str
    phone: str | None
    subject: str
    message: str
    status: str
    created_at: datetime


class PublicContactResponse(BaseModel):
    message: str
