from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user, require_roles
from app.db import get_db
from app.models.auth import User, UserRole
from app.models.school import (
    Enrollment,
    EnrollmentStatus,
    Parent,
    Student,
    StudentGuardian,
    StudentStatus,
)
from app.schemas.school import StudentCreate, StudentResponse, StudentUpdate
from app.services.school_audit import record_school_audit

router = APIRouter(prefix="/students", tags=["students"])
ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN)
READ_ROLES = ADMIN_ROLES
admin_only = require_roles(*ADMIN_ROLES)
read_staff_only = require_roles(*READ_ROLES)
super_admin_only = require_roles(UserRole.SUPER_ADMIN)


def _student_query():
    return select(Student).options(
        selectinload(Student.enrollments).selectinload(Enrollment.academic_year),
        selectinload(Student.enrollments).selectinload(Enrollment.school_class),
        selectinload(Student.enrollments).selectinload(Enrollment.section),
    )


def _student_or_404(db: Session, student_id: UUID) -> Student:
    student = db.scalar(_student_query().where(Student.id == student_id))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    return student


def _can_view_student(db: Session, student: Student, actor: User) -> bool:
    if actor.role in READ_ROLES:
        return True
    if actor.role == UserRole.STUDENT:
        return student.user_id == actor.id
    if actor.role == UserRole.PARENT:
        return (
            db.scalar(
                select(StudentGuardian.id)
                .join(Parent, StudentGuardian.parent_id == Parent.id)
                .where(
                    Parent.user_id == actor.id,
                    StudentGuardian.student_id == student.id,
                    StudentGuardian.ended_at.is_(None),
                )
            )
            is not None
        )
    return False


@router.get("", response_model=list[StudentResponse])
def list_students(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    student_status: StudentStatus | None = Query(default=None, alias="status"),
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    _actor: User = Depends(read_staff_only),
    db: Session = Depends(get_db),
) -> list[StudentResponse]:
    statement = _student_query().order_by(Student.admission_number).offset(offset).limit(limit)
    if student_status is not None:
        statement = statement.where(Student.status == student_status.value)
    if academic_year_id is not None or class_id is not None:
        statement = statement.join(Student.enrollments)
        if academic_year_id is not None:
            statement = statement.where(Enrollment.academic_year_id == academic_year_id)
        if class_id is not None:
            statement = statement.where(Enrollment.class_id == class_id)
        statement = statement.distinct()
    students = db.scalars(statement).unique().all()
    return [StudentResponse.model_validate(student) for student in students]


@router.get("/me", response_model=StudentResponse)
def my_student_profile(
    actor: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> StudentResponse:
    student = db.scalar(_student_query().where(Student.user_id == actor.id))
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No student profile is linked to this account",
        )
    return StudentResponse.model_validate(student)


@router.post("", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    actor: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
) -> StudentResponse:
    if payload.user_id is not None:
        linked_user = db.scalar(select(User).where(User.id == payload.user_id).with_for_update())
        if linked_user is None or linked_user.role != UserRole.STUDENT:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Linked account must have the STUDENT role",
            )
    student = Student(
        **payload.model_dump(exclude={"status"}),
        status=payload.status.value,
    )
    try:
        db.add(student)
        db.flush()
        record_school_audit(db, actor.id, "student", student.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admission number or linked student account is already in use",
        ) from None
    student = _student_or_404(db, student.id)
    return StudentResponse.model_validate(student)


@router.get("/{student_id}", response_model=StudentResponse)
def get_student(
    student_id: UUID,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudentResponse:
    student = _student_or_404(db, student_id)
    if not _can_view_student(db, student, actor):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this student",
        )
    return StudentResponse.model_validate(student)


@router.patch("/{student_id}", response_model=StudentResponse)
def update_student(
    student_id: UUID,
    payload: StudentUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> StudentResponse:
    student = _student_or_404(db, student_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(
        value is None and field not in {"user_id", "gender"} for field, value in changes.items()
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one valid change; required fields cannot be null",
        )
    if "user_id" in changes and changes["user_id"] is not None:
        linked_user = db.scalar(select(User).where(User.id == changes["user_id"]).with_for_update())
        if linked_user is None or linked_user.role != UserRole.STUDENT:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Linked account must have the STUDENT role",
            )
    new_birth_date = changes.get("date_of_birth", student.date_of_birth)
    new_admission_date = changes.get("admission_date", student.admission_date)
    if new_birth_date >= new_admission_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date of birth must be before the admission date",
        )
    if "status" in changes and changes["status"] != StudentStatus.ACTIVE:
        active_enrollment = db.scalar(
            select(Enrollment.id).where(
                Enrollment.student_id == student.id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        )
        if active_enrollment is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="End the active enrollment before archiving this student",
            )
    if "status" in changes and changes["status"] is not None:
        changes["status"] = changes["status"].value
    for field, value in changes.items():
        setattr(student, field, value)
    try:
        record_school_audit(
            db, actor.id, "student", student.id, "updated", {"changed_fields": len(changes)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admission number or linked student account is already in use",
        ) from None
    student = _student_or_404(db, student.id)
    return StudentResponse.model_validate(student)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_student(
    student_id: UUID,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Response:
    student = _student_or_404(db, student_id)
    if student.status == StudentStatus.INACTIVE.value:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    active_enrollment = db.scalar(
        select(Enrollment.id).where(
            Enrollment.student_id == student.id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
    )
    if active_enrollment is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="End the active enrollment before archiving this student",
        )
    student.status = StudentStatus.INACTIVE.value
    record_school_audit(db, actor.id, "student", student.id, "archived")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
