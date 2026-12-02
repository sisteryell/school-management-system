from collections.abc import Generator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db import Base, get_db
from app.main import app
from app.models.auth import AuthAuditEvent, User, UserRole
from app.modules.auth import router as auth_router

client = TestClient(app)
FRONTEND_ORIGIN = "http://localhost:3000"


@pytest.fixture
def auth_database() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    def override_get_db() -> Generator[Session, None, None]:
        with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield test_session_factory
    app.dependency_overrides.clear()
    engine.dispose()


def create_user(
    factory: sessionmaker[Session],
    role: UserRole = UserRole.PARENT,
    email: str = "parent@example.com",
) -> User:
    with factory() as db:
        user = User(
            name="Test User",
            email=email,
            password_hash=hash_password("test-password-123"),
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def test_login_issues_access_token_and_refresh_cookie(
    auth_database: sessionmaker[Session],
) -> None:
    create_user(auth_database)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "PARENT@example.com", "password": "test-password-123"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"] == "PARENT"
    assert body["access_token"]
    assert response.cookies.get("school_refresh")
    assert body["csrf_token"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "parent@example.com"


def test_localhost_alias_passes_cors_and_csrf_checks() -> None:
    origin = "http://127.0.0.1:3000"

    preflight = client.options(
        "/api/v1/students",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    csrf = client.get("/api/v1/auth/csrf", headers={"Origin": origin})

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    assert csrf.status_code == 200


def test_invalid_login_returns_generic_unauthorized(
    auth_database: sessionmaker[Session],
) -> None:
    create_user(auth_database)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_refresh_rotates_session_and_rejects_reuse(
    auth_database: sessionmaker[Session],
) -> None:
    create_user(auth_database)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "test-password-123"},
    )
    old_refresh = login.cookies["school_refresh"]
    old_csrf = login.json()["csrf_token"]

    refreshed = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "X-CSRF-Token": old_csrf,
        },
        cookies={"school_refresh": old_refresh, "school_csrf": old_csrf},
    )

    assert refreshed.status_code == 200
    new_refresh = refreshed.cookies["school_refresh"]
    assert new_refresh != old_refresh

    replay = client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": FRONTEND_ORIGIN, "X-CSRF-Token": old_csrf},
        cookies={"school_refresh": old_refresh, "school_csrf": old_csrf},
    )
    assert replay.status_code == 401

    latest = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "X-CSRF-Token": refreshed.json()["csrf_token"],
        },
        cookies={
            "school_refresh": new_refresh,
            "school_csrf": refreshed.json()["csrf_token"],
        },
    )
    assert latest.status_code == 200


def test_refresh_rejects_invalid_csrf(
    auth_database: sessionmaker[Session],
) -> None:
    create_user(auth_database)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "test-password-123"},
    )
    response = client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": FRONTEND_ORIGIN, "X-CSRF-Token": "invalid"},
        cookies={
            "school_refresh": login.cookies["school_refresh"],
            "school_csrf": login.json()["csrf_token"],
        },
    )
    assert response.status_code == 403


def test_logout_revokes_access_and_refresh_tokens(
    auth_database: sessionmaker[Session],
) -> None:
    create_user(auth_database)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "test-password-123"},
    )
    access_token = login.json()["access_token"]
    csrf_token = login.json()["csrf_token"]

    logout = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Origin": FRONTEND_ORIGIN,
            "X-CSRF-Token": csrf_token,
        },
        cookies={
            "school_refresh": login.cookies["school_refresh"],
            "school_csrf": csrf_token,
        },
    )
    assert logout.status_code == 204

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me.status_code == 401


def test_users_api_enforces_database_role(
    auth_database: sessionmaker[Session],
) -> None:
    create_user(auth_database, role=UserRole.PARENT)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "test-password-123"},
    )

    response = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 403


def test_super_admin_can_create_users_but_cannot_deactivate_self(
    auth_database: sessionmaker[Session],
) -> None:
    super_admin = create_user(auth_database, role=UserRole.SUPER_ADMIN, email="root@example.com")
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "root@example.com", "password": "test-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    too_short = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "name": "Short Password",
            "email": "short-password@example.com",
            "password": "short7!",
            "role": "PARENT",
        },
    )
    assert too_short.status_code == 422

    created = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "name": "New Accountant",
            "email": "accountant@example.com",
            "password": "passw0rd",
            "role": "ACCOUNTANT",
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "ACCOUNTANT"
    search_results = client.get(
        "/api/v1/users",
        headers=headers,
        params={"search": "NEW ACCOUNT"},
    )
    assert search_results.status_code == 200
    assert [account["email"] for account in search_results.json()] == [
        "accountant@example.com"
    ]
    with auth_database() as db:
        audit_event = db.scalar(
            select(AuthAuditEvent).where(
                AuthAuditEvent.action == "user.created",
                AuthAuditEvent.target_user_id == UUID(created.json()["id"]),
            )
        )
        assert audit_event is not None
        assert audit_event.actor_user_id == super_admin.id

    self_deactivation = client.patch(
        f"/api/v1/users/{super_admin.id}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert self_deactivation.status_code == 400


def test_deactivation_revokes_user_sessions_and_audits_change(
    auth_database: sessionmaker[Session],
) -> None:
    super_admin = create_user(auth_database, role=UserRole.SUPER_ADMIN, email="root@example.com")
    target_user = create_user(auth_database, role=UserRole.TEACHER, email="teacher@example.com")
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "root@example.com", "password": "test-password-123"},
    )
    target_login = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@example.com", "password": "test-password-123"},
    )

    deactivated = client.patch(
        f"/api/v1/users/{target_user.id}/status",
        headers={"Authorization": f"Bearer {admin_login.json()['access_token']}"},
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    old_access = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {target_login.json()['access_token']}"},
    )
    assert old_access.status_code == 401
    old_refresh = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "X-CSRF-Token": target_login.json()["csrf_token"],
        },
        cookies={
            "school_refresh": target_login.cookies["school_refresh"],
            "school_csrf": target_login.json()["csrf_token"],
        },
    )
    assert old_refresh.status_code == 401

    with auth_database() as db:
        audit_event = db.scalar(
            select(AuthAuditEvent).where(
                AuthAuditEvent.action == "user.status_changed",
                AuthAuditEvent.target_user_id == UUID(str(target_user.id)),
            )
        )
        assert audit_event is not None
        assert audit_event.actor_user_id == super_admin.id


def test_password_reset_invalidates_existing_refresh_sessions(
    auth_database: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = create_user(auth_database)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "test-password-123"},
    )
    delivered_tokens: list[str | None] = []
    monkeypatch.setattr(
        auth_router,
        "send_password_reset_email",
        lambda _email, token: delivered_tokens.append(token),
    )
    from app.core.config import settings

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from_email", "school@example.com")

    requested = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "parent@example.com"},
    )
    assert requested.status_code == 202
    reset_token = delivered_tokens[0]
    assert reset_token is not None

    too_short = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "short7!"},
    )
    assert too_short.status_code == 422

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "passw0rd"},
    )
    assert reset.status_code == 200
    old_access = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert old_access.status_code == 401

    old_session_refresh = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "X-CSRF-Token": login.json()["csrf_token"],
        },
        cookies={
            "school_refresh": login.cookies["school_refresh"],
            "school_csrf": login.json()["csrf_token"],
        },
    )
    assert old_session_refresh.status_code == 401

    with auth_database() as db:
        updated_user = db.get(User, user.id)
        assert updated_user is not None
        assert updated_user.password_hash != "test-password-123"


def test_csrf_bootstrap_requires_allowed_origin() -> None:
    response = client.get(
        "/api/v1/auth/csrf",
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
