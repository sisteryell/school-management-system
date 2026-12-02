from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db import Base, get_db
from app.main import app
from app.models.auth import User, UserRole
from app.models.site_content import ContactMessage


def _account(factory: sessionmaker[Session], role: UserRole) -> User:
    with factory() as db:
        user = User(
            name=f"Test {role.value.title()}",
            email=f"{role.value.lower()}-{uuid4().hex}@example.test",
            password_hash=hash_password("test-password-123"),
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def _login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_public_site_content_visibility_contact_and_authorization() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session, None, None]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    admin = _account(factory, UserRole.ADMIN)
    parent = _account(factory, UserRole.PARENT)
    now = datetime.now(timezone.utc)

    try:
        with TestClient(app) as client:
            admin_headers = _login(client, admin.email)
            parent_headers = _login(client, parent.email)
            assert (
                client.get("/api/v1/site-content/announcements").status_code == 401
            )
            assert (
                client.get(
                    "/api/v1/site-content/announcements",
                    headers=parent_headers,
                ).status_code
                == 403
            )

            published = client.post(
                "/api/v1/site-content/announcements",
                headers=admin_headers,
                json={
                    "title": "School reopening",
                    "slug": "school-reopening",
                    "summary": "A new term begins soon.",
                    "body": "Please review the term calendar.",
                    "is_published": True,
                },
            )
            assert published.status_code == 201, published.text
            announcement_id = published.json()["id"]
            hidden = client.post(
                "/api/v1/site-content/announcements",
                headers=admin_headers,
                json={
                    "title": "Draft update",
                    "slug": "draft-update",
                    "body": "This has not been published.",
                },
            )
            assert hidden.status_code == 201, hidden.text

            public_announcements = client.get("/api/v1/public/announcements")
            assert public_announcements.status_code == 200
            assert [item["slug"] for item in public_announcements.json()] == [
                "school-reopening"
            ]
            assert client.get("/api/v1/public/events").json() == []
            assert client.get("/api/v1/public/gallery").json() == []

            event = client.post(
                "/api/v1/site-content/events",
                headers=admin_headers,
                json={
                    "title": "Open day",
                    "slug": "open-day",
                    "description": "Visit the school and meet our team.",
                    "starts_at": (now + timedelta(days=10)).isoformat(),
                    "ends_at": (now + timedelta(days=10, hours=2)).isoformat(),
                    "location": "Jamshedpur",
                    "is_published": True,
                },
            )
            assert event.status_code == 201, event.text
            assert [item["slug"] for item in client.get("/api/v1/public/events").json()] == [
                "open-day"
            ]

            invalid_event = client.post(
                "/api/v1/site-content/events",
                headers=admin_headers,
                json={
                    "title": "Invalid event",
                    "slug": "invalid-event",
                    "description": "End precedes start.",
                    "starts_at": (now + timedelta(days=10)).isoformat(),
                    "ends_at": (now + timedelta(days=9)).isoformat(),
                },
            )
            assert invalid_event.status_code == 422

            gallery_item = client.post(
                "/api/v1/site-content/gallery",
                headers=admin_headers,
                json={
                    "title": "Campus life",
                    "image_url": "https://images.example.test/campus.jpg",
                    "image_alt": "Students learning together",
                    "is_published": True,
                },
            )
            assert gallery_item.status_code == 201, gallery_item.text
            assert len(client.get("/api/v1/public/gallery").json()) == 1

            unsafe_image = client.post(
                "/api/v1/site-content/gallery",
                headers=admin_headers,
                json={
                    "title": "Unsafe image",
                    "image_url": "javascript:alert(1)",
                    "image_alt": "Unsafe",
                },
            )
            assert unsafe_image.status_code == 422

            contact = client.post(
                "/api/v1/public/contact",
                json={
                    "name": "A parent",
                    "email": "PARENT@example.test",
                    "phone": "+91 9876543210",
                    "subject": "Admissions",
                    "message": "Please share admission information.",
                },
            )
            assert contact.status_code == 201, contact.text
            assert contact.json()["message"] == "Thank you. Your message has been received."

            with factory() as db:
                saved_message = db.scalar(select(ContactMessage))
                assert saved_message is not None
                assert saved_message.email == "parent@example.test"
                message_id = saved_message.id

            updated_status = client.patch(
                f"/api/v1/site-content/contact-messages/{message_id}",
                headers=admin_headers,
                json={"status": "READ"},
            )
            assert updated_status.status_code == 200, updated_status.text
            assert updated_status.json()["status"] == "READ"

            update = client.patch(
                f"/api/v1/site-content/announcements/{announcement_id}",
                headers=admin_headers,
                json={"is_published": False},
            )
            assert update.status_code == 200, update.text
            assert client.get("/api/v1/public/announcements").json() == []
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
