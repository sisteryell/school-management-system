from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user, require_roles
from app.db import get_db
from app.models.auth import User, UserRole
from app.models.school import (
    Enrollment,
    Parent,
    Student,
    StudentGuardian,
)
from app.schemas.school import (
    ParentCreate,
    ParentResponse,
    ParentStudentResponse,
    ParentUpdate,
    StudentGuardianCreate,
    StudentGuardianResponse,
    StudentResponse,
)
from app.services.school_audit import record_school_audit

router = APIRouter(prefix="/parents", tags=["parents"])
guardian_router = APIRouter(prefix="/students", tags=["student guardians"])
ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN)
admin_only = require_roles(*ADMIN_ROLES)
super_admin_only = require_roles(UserRole.SUPER_ADMIN)


def _parent_query():
    return select(Parent).options(selectinload(Parent.user))


def _parent_or_404(db: Session, parent_id: UUID) -> Parent:
    parent = db.scalar(_parent_query().where(Parent.id == parent_id))
    if parent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    return parent


def _student_query():
    return select(Student).options(
        selectinload(Student.enrollments).selectinload(Enrollment.academic_year),
        selectinload(Student.enrollments).selectinload(Enrollment.school_class),
        selectinload(Student.enrollments).selectinload(Enrollment.section),
    )


def _parent_student_response(guardian: StudentGuardian) -> ParentStudentResponse:
    return ParentStudentResponse(
        relationship=guardian.relationship,
        is_primary=guardian.is_primary,
        can_pay_fees=guardian.can_pay_fees,
        student=StudentResponse.model_validate(guardian.student),
    )


@router.get("", response_model=list[ParentResponse])
def list_parents(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[ParentResponse]:
    parents = db.scalars(
        _parent_query().order_by(Parent.created_at.desc(), Parent.id).offset(offset).limit(limit)
    ).all()
    return [ParentResponse.model_validate(parent) for parent in parents]


@router.get("/me/students", response_model=list[ParentStudentResponse])
def my_children(
    actor: User = Depends(require_roles(UserRole.PARENT)),
    db: Session = Depends(get_db),
) -> list[ParentStudentResponse]:
    parent = db.scalar(
        select(Parent)
        .options(
            selectinload(Parent.student_guardians)
            .selectinload(StudentGuardian.student)
            .selectinload(Student.enrollments)
            .selectinload(Enrollment.academic_year),
            selectinload(Parent.student_guardians)
            .selectinload(StudentGuardian.student)
            .selectinload(Student.enrollments)
            .selectinload(Enrollment.school_class),
            selectinload(Parent.student_guardians)
            .selectinload(StudentGuardian.student)
            .selectinload(Student.enrollments)
            .selectinload(Enrollment.section),
        )
        .where(Parent.user_id == actor.id)
    )
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No parent profile is linked to this account",
        )
    guardians = sorted(
        (link for link in parent.student_guardians if link.ended_at is None),
        key=lambda link: (not link.is_primary, link.student.first_name, link.student.last_name),
    )
    return [_parent_student_response(link) for link in guardians]


@router.post("", response_model=ParentResponse, status_code=status.HTTP_201_CREATED)
def create_parent(
    payload: ParentCreate,
    actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> ParentResponse:
    user = db.scalar(select(User).where(User.id == payload.user_id).with_for_update())
    if user is None or user.role != UserRole.PARENT:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Linked account must have the PARENT role",
        )
    parent = Parent(**payload.model_dump())
    try:
        db.add(parent)
        db.flush()
        record_school_audit(db, actor.id, "parent", parent.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A parent profile already exists for this account",
        ) from None
    return ParentResponse.model_validate(_parent_or_404(db, parent.id))


@router.get("/me", response_model=ParentResponse)
def my_parent_profile(
    actor: User = Depends(require_roles(UserRole.PARENT)),
    db: Session = Depends(get_db),
) -> ParentResponse:
    parent = db.scalar(_parent_query().where(Parent.user_id == actor.id))
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No parent profile is linked to this account",
        )
    return ParentResponse.model_validate(parent)


@router.get("/{parent_id}", response_model=ParentResponse)
def get_parent(
    parent_id: UUID,
    _actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> ParentResponse:
    return ParentResponse.model_validate(_parent_or_404(db, parent_id))


@router.put("/{parent_id}", response_model=ParentResponse)
def update_parent(
    parent_id: UUID,
    payload: ParentUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> ParentResponse:
    parent = _parent_or_404(db, parent_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one field to update",
        )
    for field, value in changes.items():
        setattr(parent, field, value)
    record_school_audit(
        db, actor.id, "parent", parent.id, "updated", {"changed_fields": len(changes)}
    )
    db.commit()
    return ParentResponse.model_validate(_parent_or_404(db, parent.id))


@router.get("/{parent_id}/students", response_model=list[ParentStudentResponse])
def parent_students(
    parent_id: UUID,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ParentStudentResponse]:
    parent = db.scalar(
        select(Parent)
        .options(
            selectinload(Parent.student_guardians)
            .selectinload(StudentGuardian.student)
            .selectinload(Student.enrollments)
            .selectinload(Enrollment.academic_year),
            selectinload(Parent.student_guardians)
            .selectinload(StudentGuardian.student)
            .selectinload(Student.enrollments)
            .selectinload(Enrollment.school_class),
            selectinload(Parent.student_guardians)
            .selectinload(StudentGuardian.student)
            .selectinload(Student.enrollments)
            .selectinload(Enrollment.section),
        )
        .where(Parent.id == parent_id)
    )
    if parent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    if actor.role not in ADMIN_ROLES and not (
        actor.role == UserRole.PARENT and parent.user_id == actor.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access these students",
        )
    guardians = sorted(
        (link for link in parent.student_guardians if link.ended_at is None),
        key=lambda link: (not link.is_primary, link.student.first_name, link.student.last_name),
    )
    return [_parent_student_response(link) for link in guardians]


@guardian_router.get("/{student_id}/guardians", response_model=list[StudentGuardianResponse])
def student_guardians(
    student_id: UUID,
    _actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[StudentGuardianResponse]:
    student_exists = db.scalar(select(Student.id).where(Student.id == student_id))
    if student_exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    links = db.scalars(
        select(StudentGuardian)
        .options(selectinload(StudentGuardian.parent).selectinload(Parent.user))
        .where(StudentGuardian.student_id == student_id, StudentGuardian.ended_at.is_(None))
        .order_by(StudentGuardian.is_primary.desc(), StudentGuardian.created_at)
    ).all()
    return [StudentGuardianResponse.model_validate(link) for link in links]


@guardian_router.post(
    "/{student_id}/guardians",
    response_model=StudentGuardianResponse,
    status_code=status.HTTP_201_CREATED,
)
def link_guardian(
    student_id: UUID,
    payload: StudentGuardianCreate,
    actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> StudentGuardianResponse:
    student = db.scalar(select(Student).where(Student.id == student_id))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    parent = db.scalar(
        select(Parent).options(selectinload(Parent.user)).where(Parent.id == payload.parent_id)
    )
    if parent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    if payload.is_primary:
        db.execute(
            update(StudentGuardian)
            .where(
                StudentGuardian.student_id == student_id,
                StudentGuardian.ended_at.is_(None),
                StudentGuardian.is_primary.is_(True),
            )
            .values(is_primary=False)
        )
    link = StudentGuardian(
        student_id=student_id,
        **payload.model_dump(),
    )
    try:
        db.add(link)
        db.flush()
        record_school_audit(
            db, actor.id, "student_guardian", link.id, "created", {"student_id": str(student_id)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This parent is already linked to the student",
        ) from None
    link = db.scalar(
        select(StudentGuardian)
        .options(selectinload(StudentGuardian.parent).selectinload(Parent.user))
        .where(StudentGuardian.id == link.id)
    )
    return StudentGuardianResponse.model_validate(link)


@guardian_router.delete(
    "/{student_id}/guardians/{guardian_id}", status_code=status.HTTP_204_NO_CONTENT
)
def end_guardian_link(
    student_id: UUID,
    guardian_id: UUID,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Response:
    link = db.scalar(
        select(StudentGuardian).where(
            StudentGuardian.id == guardian_id,
            StudentGuardian.student_id == student_id,
            StudentGuardian.ended_at.is_(None),
        )
    )
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian link not found")
    link.ended_at = datetime.now(timezone.utc)
    link.is_primary = False
    record_school_audit(db, actor.id, "student_guardian", link.id, "ended")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
