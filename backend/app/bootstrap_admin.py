from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.db import session_factory
from app.models.auth import User, UserRole
from app.schemas.auth import EMAIL_PATTERN
from app.services.audit import record_auth_event


def main() -> None:
    name = input("Super-admin name: ").strip()
    email = input("Super-admin email: ").strip().lower()
    password = getpass("Password (8+ characters): ")
    if not name or not EMAIL_PATTERN.fullmatch(email) or len(password) < 8:
        raise SystemExit("Name, valid email, and password of at least 8 characters are required.")

    with session_factory() as db:
        existing = db.scalar(select(User.id).where(User.role == UserRole.SUPER_ADMIN))
        if existing:
            raise SystemExit("A super-admin already exists; use the user-management API.")
        user = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role=UserRole.SUPER_ADMIN,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        try:
            db.flush()
            record_auth_event(db, "user.bootstrap_created", None, user.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise

    print(f"Super-admin account created for {email}.")


if __name__ == "__main__":
    main()
