from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.security import hash_password
from app.db import get_db
from app.models.auth import RefreshSession, User, UserRole
from app.models.school import Parent, Student
from app.schemas.auth import (
    UserCreate,
    UserListItem,
    UserProfileCandidate,
    UserRoleUpdate,
    UserStatusUpdate,
)
from app.services.audit import record_auth_event

router = APIRouter(prefix="/users", tags=["users"])
super_admin_only = require_roles(UserRole.SUPER_ADMIN)
profile_admin = super_admin_only


@router.get("/profile-candidates", response_model=list[UserProfileCandidate])
def list_profile_candidates(
    role: Literal["PARENT", "STUDENT"],
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(profile_admin),
    db: Session = Depends(get_db),
) -> list[UserProfileCandidate]:
    statement = select(User).where(
        User.role == UserRole(role),
        User.is_active.is_(True),
    )
    if role == "PARENT":
        statement = statement.where(~select(Parent.id).where(Parent.user_id == User.id).exists())
    else:
        statement = statement.where(~select(Student.id).where(Student.user_id == User.id).exists())
    users = db.scalars(statement.order_by(User.name, User.id).offset(offset).limit(limit)).all()
    return [UserProfileCandidate.model_validate(user) for user in users]


@router.get("", response_model=list[UserListItem])
def list_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=160),
    _actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> list[UserListItem]:
    statement = select(User)
    search_text = search.strip() if search else ""
    if search_text:
        escaped_search = search_text.lower()
        statement = statement.where(
            or_(
                func.lower(User.name).contains(escaped_search, autoescape=True),
                func.lower(User.email).contains(escaped_search, autoescape=True),
                func.lower(User.phone).contains(escaped_search, autoescape=True),
            )
        )
    users = db.scalars(
        statement.order_by(User.created_at.desc(), User.id).offset(offset).limit(limit)
    )
    return [UserListItem.model_validate(user) for user in users]


@router.post("", response_model=UserListItem, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    _actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> UserListItem:
    user = User(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
        is_verified=True,
    )
    try:
        db.add(user)
        db.flush()
        record_auth_event(
            db,
            "user.created",
            _actor.id,
            user.id,
            {"role": payload.role.value},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email or phone already exists",
        ) from None
    db.refresh(user)
    return UserListItem.model_validate(user)


@router.patch("/{user_id}/role", response_model=UserListItem)
def update_user_role(
    user_id: UUID,
    payload: UserRoleUpdate,
    actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> UserListItem:
    active_super_admin_ids = list(
        db.scalars(
            select(User.id)
            .where(User.role == UserRole.SUPER_ADMIN, User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
        )
    )
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.role != UserRole.PARENT and db.scalar(
        select(Parent.id).where(Parent.user_id == user.id)
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Remove or transfer the parent profile before changing this account role",
        )
    if payload.role != UserRole.STUDENT and db.scalar(
        select(Student.id).where(Student.user_id == user.id)
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unlink the student profile before changing this account role",
        )
    if user.id == actor.id and payload.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot remove your own super-admin role",
        )
    if (
        user.is_active
        and user.role == UserRole.SUPER_ADMIN
        and payload.role != UserRole.SUPER_ADMIN
        and len(active_super_admin_ids) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="At least one active super-admin must remain",
        )
    old_role = user.role
    user.role = payload.role
    record_auth_event(
        db,
        "user.role_changed",
        actor.id,
        user.id,
        {"from": old_role.value, "to": payload.role.value},
    )
    db.commit()
    db.refresh(user)
    return UserListItem.model_validate(user)


@router.patch("/{user_id}/status", response_model=UserListItem)
def update_user_status(
    user_id: UUID,
    payload: UserStatusUpdate,
    actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> UserListItem:
    active_super_admin_ids = list(
        db.scalars(
            select(User.id)
            .where(User.role == UserRole.SUPER_ADMIN, User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
        )
    )
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == actor.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account",
        )
    if (
        user.role == UserRole.SUPER_ADMIN
        and user.is_active
        and not payload.is_active
        and len(active_super_admin_ids) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="At least one active super-admin must remain",
        )
    old_status = user.is_active
    user.is_active = payload.is_active
    if old_status != payload.is_active:
        user.token_version += 1
        db.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=func.now())
        )
        record_auth_event(
            db,
            "user.status_changed",
            actor.id,
            user.id,
            {"from": old_status, "to": payload.is_active},
        )
    db.commit()
    db.refresh(user)
    return UserListItem.model_validate(user)
