from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_roles
from app.db import get_db
from app.models.auth import User, UserRole
from app.models.school import (
    AcademicYear,
    Enrollment,
    EnrollmentStatus,
    SchoolClass,
    Section,
    Student,
)
from app.schemas.school import (
    AcademicYearCreate,
    AcademicYearResponse,
    AcademicYearUpdate,
    EnrollmentCreate,
    EnrollmentResponse,
    EnrollmentUpdate,
    SchoolClassCreate,
    SchoolClassResponse,
    SchoolClassUpdate,
    SectionCreate,
    SectionResponse,
    SectionUpdate,
)
from app.services.school_audit import record_school_audit

router = APIRouter(tags=["academic management"])
ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN)
READ_ROLES = (
    *ADMIN_ROLES,
    UserRole.ACCOUNTANT,
    UserRole.TEACHER,
    UserRole.PARENT,
    UserRole.STUDENT,
)
admin_only = require_roles(*ADMIN_ROLES)
read_roles = require_roles(*READ_ROLES)


def _enrollment_query():
    return select(Enrollment).options(
        selectinload(Enrollment.academic_year),
        selectinload(Enrollment.school_class),
        selectinload(Enrollment.section),
    )


@router.get("/academic-years", response_model=list[AcademicYearResponse])
def list_academic_years(
    _actor: User = Depends(read_roles),
    db: Session = Depends(get_db),
) -> list[AcademicYearResponse]:
    years = db.scalars(
        select(AcademicYear).order_by(AcademicYear.start_date.desc(), AcademicYear.name)
    ).all()
    return [AcademicYearResponse.model_validate(year) for year in years]


@router.post(
    "/academic-years",
    response_model=AcademicYearResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_academic_year(
    payload: AcademicYearCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> AcademicYearResponse:
    if payload.is_current:
        db.execute(
            update(AcademicYear).where(AcademicYear.is_current.is_(True)).values(is_current=False)
        )
    year = AcademicYear(**payload.model_dump())
    try:
        db.add(year)
        db.flush()
        record_school_audit(db, actor.id, "academic_year", year.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An academic year with this name already exists",
        ) from None
    return AcademicYearResponse.model_validate(
        db.scalar(select(AcademicYear).where(AcademicYear.id == year.id))
    )


@router.patch("/academic-years/{year_id}", response_model=AcademicYearResponse)
def update_academic_year(
    year_id: UUID,
    payload: AcademicYearUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> AcademicYearResponse:
    year = db.scalar(select(AcademicYear).where(AcademicYear.id == year_id).with_for_update())
    if year is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one non-null field to update",
        )
    start_date = changes.get("start_date", year.start_date)
    end_date = changes.get("end_date", year.end_date)
    if end_date <= start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Academic year end date must be after its start date",
        )
    if changes.get("is_current") is True:
        db.execute(
            update(AcademicYear)
            .where(AcademicYear.id != year.id, AcademicYear.is_current.is_(True))
            .values(is_current=False)
        )
    for field, value in changes.items():
        setattr(year, field, value)
    try:
        record_school_audit(
            db, actor.id, "academic_year", year.id, "updated", {"changed_fields": len(changes)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An academic year with this name already exists",
        ) from None
    db.refresh(year)
    return AcademicYearResponse.model_validate(year)


@router.get("/classes", response_model=list[SchoolClassResponse])
def list_classes(
    include_inactive: bool = False,
    _actor: User = Depends(read_roles),
    db: Session = Depends(get_db),
) -> list[SchoolClassResponse]:
    statement = select(SchoolClass).order_by(SchoolClass.display_order, SchoolClass.name)
    if not include_inactive:
        statement = statement.where(SchoolClass.is_active.is_(True))
    classes = db.scalars(statement).all()
    return [SchoolClassResponse.model_validate(school_class) for school_class in classes]


@router.post("/classes", response_model=SchoolClassResponse, status_code=status.HTTP_201_CREATED)
def create_class(
    payload: SchoolClassCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> SchoolClassResponse:
    school_class = SchoolClass(**payload.model_dump())
    try:
        db.add(school_class)
        db.flush()
        record_school_audit(db, actor.id, "class", school_class.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A class with this name already exists",
        ) from None
    db.refresh(school_class)
    return SchoolClassResponse.model_validate(school_class)


@router.patch("/classes/{class_id}", response_model=SchoolClassResponse)
def update_class(
    class_id: UUID,
    payload: SchoolClassUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> SchoolClassResponse:
    school_class = db.scalar(
        select(SchoolClass).where(SchoolClass.id == class_id).with_for_update()
    )
    if school_class is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one non-null field to update",
        )
    for field, value in changes.items():
        setattr(school_class, field, value)
    try:
        record_school_audit(
            db, actor.id, "class", school_class.id, "updated", {"changed_fields": len(changes)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A class with this name already exists",
        ) from None
    db.refresh(school_class)
    return SchoolClassResponse.model_validate(school_class)


@router.get("/sections", response_model=list[SectionResponse])
def list_sections(
    class_id: UUID | None = None,
    include_inactive: bool = False,
    _actor: User = Depends(read_roles),
    db: Session = Depends(get_db),
) -> list[SectionResponse]:
    statement = select(Section).order_by(Section.class_id, Section.name)
    if class_id is not None:
        statement = statement.where(Section.class_id == class_id)
    if not include_inactive:
        statement = statement.where(Section.is_active.is_(True))
    sections = db.scalars(statement).all()
    return [SectionResponse.model_validate(section) for section in sections]


@router.post("/sections", response_model=SectionResponse, status_code=status.HTTP_201_CREATED)
def create_section(
    payload: SectionCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> SectionResponse:
    school_class = db.scalar(select(SchoolClass).where(SchoolClass.id == payload.class_id))
    if school_class is None or not school_class.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Section must belong to an active class",
        )
    section = Section(**payload.model_dump())
    try:
        db.add(section)
        db.flush()
        record_school_audit(db, actor.id, "section", section.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A section with this name already exists in the class",
        ) from None
    db.refresh(section)
    return SectionResponse.model_validate(section)


@router.patch("/sections/{section_id}", response_model=SectionResponse)
def update_section(
    section_id: UUID,
    payload: SectionUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> SectionResponse:
    section = db.scalar(select(Section).where(Section.id == section_id).with_for_update())
    if section is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one non-null field to update",
        )
    for field, value in changes.items():
        setattr(section, field, value)
    try:
        record_school_audit(
            db, actor.id, "section", section.id, "updated", {"changed_fields": len(changes)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A section with this name already exists in the class",
        ) from None
    db.refresh(section)
    return SectionResponse.model_validate(section)


@router.get("/enrollments", response_model=list[EnrollmentResponse])
def list_enrollments(
    student_id: UUID | None = None,
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    enrollment_status: EnrollmentStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[EnrollmentResponse]:
    statement = (
        _enrollment_query().order_by(Enrollment.created_at.desc()).offset(offset).limit(limit)
    )
    if student_id is not None:
        statement = statement.where(Enrollment.student_id == student_id)
    if academic_year_id is not None:
        statement = statement.where(Enrollment.academic_year_id == academic_year_id)
    if class_id is not None:
        statement = statement.where(Enrollment.class_id == class_id)
    if enrollment_status is not None:
        statement = statement.where(Enrollment.status == enrollment_status.value)
    enrollments = db.scalars(statement).all()
    return [EnrollmentResponse.model_validate(enrollment) for enrollment in enrollments]


@router.post("/enrollments", response_model=EnrollmentResponse, status_code=status.HTTP_201_CREATED)
def create_enrollment(
    payload: EnrollmentCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> EnrollmentResponse:
    student = db.scalar(select(Student).where(Student.id == payload.student_id).with_for_update())
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    if student.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only active students can be enrolled",
        )
    academic_year = db.scalar(
        select(AcademicYear).where(AcademicYear.id == payload.academic_year_id)
    )
    if academic_year is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found")
    school_class = db.scalar(select(SchoolClass).where(SchoolClass.id == payload.class_id))
    if school_class is None or not school_class.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Class is inactive or missing"
        )
    section = db.scalar(select(Section).where(Section.id == payload.section_id))
    if section is None or not section.is_active or section.class_id != payload.class_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Section must be active and belong to the selected class",
        )
    enrollment = Enrollment(**payload.model_dump())
    try:
        db.add(enrollment)
        db.flush()
        record_school_audit(db, actor.id, "enrollment", enrollment.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Student is already enrolled for this academic year or the roll number is in use"
            ),
        ) from None
    enrollment = db.scalar(_enrollment_query().where(Enrollment.id == enrollment.id))
    return EnrollmentResponse.model_validate(enrollment)


@router.patch("/enrollments/{enrollment_id}", response_model=EnrollmentResponse)
def update_enrollment(
    enrollment_id: UUID,
    payload: EnrollmentUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> EnrollmentResponse:
    enrollment = db.scalar(
        select(Enrollment).where(Enrollment.id == enrollment_id).with_for_update()
    )
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    enrollment.status = payload.status.value
    record_school_audit(
        db,
        actor.id,
        "enrollment",
        enrollment.id,
        "status_changed",
        {"status": payload.status.value},
    )
    db.commit()
    enrollment = db.scalar(_enrollment_query().where(Enrollment.id == enrollment_id))
    return EnrollmentResponse.model_validate(enrollment)
