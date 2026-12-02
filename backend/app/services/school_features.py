from datetime import date, datetime, time, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.auth import User, UserRole
from app.models.school import (
    AcademicYear,
    Enrollment,
    EnrollmentStatus,
    Parent,
    Section,
    Student,
    StudentGuardian,
)
from app.models.school_features import (
    AttendanceRecord,
    Examination,
    ExamStatus,
    ExamSubject,
    InAppNotification,
    NotificationAudience,
    StaffMember,
    StudentMark,
    Subject,
    Teacher,
    TeachingAssignment,
    TimetableEntry,
)
from app.schemas.school_features import (
    AttendanceBulkInput,
    AttendanceResponse,
    EnrollmentSummary,
    ExaminationCreate,
    ExaminationResponse,
    ExamResultResponse,
    ExamResultSubject,
    MarksBulkInput,
    MyAttendanceResponse,
    NotificationBroadcastCreate,
    NotificationBroadcastResponse,
    NotificationResponse,
    StaffCandidate,
    StaffCreate,
    StaffResponse,
    StaffUpdate,
    StudentMarkResponse,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
    TeachingAssignmentCreate,
    TeachingAssignmentResponse,
    TimetableCreate,
    TimetableResponse,
    TimetableUpdate,
)
from app.services.school_audit import record_school_audit

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN)
ACADEMIC_ROLES = (*ADMIN_ROLES, UserRole.TEACHER)
STAFF_ACCOUNT_ROLES = (UserRole.ADMIN, UserRole.ACCOUNTANT, UserRole.TEACHER)


def _http_error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _not_found(detail: str) -> HTTPException:
    return _http_error(status.HTTP_404_NOT_FOUND, detail)


def _conflict(detail: str) -> HTTPException:
    return _http_error(status.HTTP_409_CONFLICT, detail)


def _staff_query():
    return select(StaffMember).options(
        selectinload(StaffMember.user),
        selectinload(StaffMember.teacher_profile),
    )


def _assignment_query():
    return select(TeachingAssignment).options(
        selectinload(TeachingAssignment.academic_year),
        selectinload(TeachingAssignment.section),
        selectinload(TeachingAssignment.subject),
        selectinload(TeachingAssignment.teacher),
    )


def _attendance_query():
    return select(AttendanceRecord).options(
        selectinload(AttendanceRecord.enrollment).selectinload(Enrollment.student),
    )


def _timetable_query():
    return select(TimetableEntry).options(
        selectinload(TimetableEntry.teaching_assignment).selectinload(
            TeachingAssignment.academic_year
        ),
        selectinload(TimetableEntry.teaching_assignment).selectinload(TeachingAssignment.section),
        selectinload(TimetableEntry.teaching_assignment).selectinload(TeachingAssignment.subject),
        selectinload(TimetableEntry.teaching_assignment).selectinload(TeachingAssignment.teacher),
    )


def _examination_query():
    return select(Examination).options(
        selectinload(Examination.academic_year),
        selectinload(Examination.section),
        selectinload(Examination.exam_subjects).selectinload(ExamSubject.subject),
    )


def _get_staff(db: Session, staff_id: UUID) -> StaffMember:
    row = db.scalar(_staff_query().where(StaffMember.id == staff_id))
    if row is None:
        raise _not_found("Staff profile not found")
    return row


def _get_teacher_id(db: Session, user_id: UUID, *, active_only: bool = True) -> UUID:
    statement = (
        select(Teacher.id)
        .join(StaffMember, StaffMember.id == Teacher.staff_member_id)
        .where(StaffMember.user_id == user_id)
    )
    if active_only:
        statement = statement.where(StaffMember.status == "ACTIVE")
    teacher_id = db.scalar(statement)
    if teacher_id is None:
        raise _http_error(
            status.HTTP_403_FORBIDDEN,
            "An active teacher profile is required for this operation",
        )
    return teacher_id


def _teacher_has_assignment(
    db: Session, actor: User, section_id: UUID, academic_year_id: UUID
) -> bool:
    teacher_id = db.scalar(
        select(Teacher.id)
        .join(StaffMember, StaffMember.id == Teacher.staff_member_id)
        .where(StaffMember.user_id == actor.id, StaffMember.status == "ACTIVE")
    )
    if teacher_id is None:
        return False
    return (
        db.scalar(
            select(TeachingAssignment.id).where(
                TeachingAssignment.teacher_id == teacher_id,
                TeachingAssignment.section_id == section_id,
                TeachingAssignment.academic_year_id == academic_year_id,
            )
        )
        is not None
    )


def _assert_academic_access(
    db: Session, actor: User, section_id: UUID, academic_year_id: UUID
) -> None:
    if actor.role in ADMIN_ROLES:
        return
    if actor.role == UserRole.TEACHER and _teacher_has_assignment(
        db, actor, section_id, academic_year_id
    ):
        return
    raise _http_error(status.HTTP_403_FORBIDDEN, "You are not assigned to this class section")


def _student_access_ids(db: Session, actor: User, requested_id: UUID | None = None) -> list[UUID]:
    if actor.role == UserRole.STUDENT:
        statement = select(Student.id).where(Student.user_id == actor.id)
    elif actor.role == UserRole.PARENT:
        statement = (
            select(StudentGuardian.student_id)
            .join(Parent, Parent.id == StudentGuardian.parent_id)
            .where(Parent.user_id == actor.id, StudentGuardian.ended_at.is_(None))
        )
    else:
        raise _http_error(status.HTTP_403_FORBIDDEN, "Student ownership is required")
    if requested_id is not None:
        statement = statement.where(
            Student.id == requested_id
            if actor.role == UserRole.STUDENT
            else StudentGuardian.student_id == requested_id
        )
    ids = list(db.scalars(statement).all())
    if requested_id is not None and requested_id not in ids:
        raise _http_error(status.HTTP_403_FORBIDDEN, "You cannot access this student")
    return ids


def list_staff(db: Session, limit: int, offset: int) -> list[StaffResponse]:
    rows = db.scalars(
        _staff_query().order_by(StaffMember.employee_number).offset(offset).limit(limit)
    ).all()
    return [StaffResponse.model_validate(row) for row in rows]


def list_staff_candidates(db: Session, limit: int, offset: int) -> list[StaffCandidate]:
    existing_staff = select(StaffMember.id).where(StaffMember.user_id == User.id).exists()
    users = db.scalars(
        select(User)
        .where(
            User.role.in_(STAFF_ACCOUNT_ROLES),
            User.is_active.is_(True),
            ~existing_staff,
        )
        .order_by(User.name, User.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [StaffCandidate.model_validate(user) for user in users]


def create_staff(db: Session, actor: User, payload: StaffCreate) -> StaffResponse:
    user = db.scalar(select(User).where(User.id == payload.user_id).with_for_update())
    if user is None or user.role not in STAFF_ACCOUNT_ROLES:
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Staff profile must reference an active ADMIN, ACCOUNTANT, or TEACHER account",
        )
    if not user.is_active:
        raise _conflict("Inactive accounts cannot receive staff profiles")
    staff = StaffMember(
        user_id=user.id,
        employee_number=payload.employee_number,
        designation=payload.designation,
        joined_on=payload.joined_on,
        status="ACTIVE",
    )
    if user.role == UserRole.TEACHER:
        staff.teacher_profile = Teacher(specialization=payload.specialization)
    elif payload.specialization:
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Specialization is only valid for a teacher account",
        )
    try:
        db.add(staff)
        db.flush()
        record_school_audit(db, actor.id, "staff_member", staff.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("This account or employee number already has a staff profile") from None
    return StaffResponse.model_validate(_get_staff(db, staff.id))


def update_staff(db: Session, actor: User, staff_id: UUID, payload: StaffUpdate) -> StaffResponse:
    staff = db.scalar(select(StaffMember).where(StaffMember.id == staff_id).with_for_update())
    if staff is None:
        raise _not_found("Staff profile not found")
    changes = payload.model_dump(exclude_unset=True)
    specialization = changes.pop("specialization", None) if "specialization" in changes else None
    if not changes and "specialization" not in payload.model_fields_set:
        raise _http_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Provide at least one change")
    if any(value is None for value in changes.values()):
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Staff fields cannot be cleared with null values",
        )
    if specialization is not None or "specialization" in payload.model_fields_set:
        teacher = db.scalar(select(Teacher).where(Teacher.staff_member_id == staff.id))
        if teacher is None:
            raise _http_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Only teacher staff profiles have a specialization",
            )
        teacher.specialization = specialization
    for field, value in changes.items():
        setattr(staff, field, value)
    record_school_audit(
        db,
        actor.id,
        "staff_member",
        staff.id,
        "updated",
        {"changed_fields": len(payload.model_fields_set)},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Employee number is already in use") from None
    return StaffResponse.model_validate(_get_staff(db, staff.id))


def list_subjects(db: Session, include_inactive: bool) -> list[SubjectResponse]:
    statement = select(Subject).order_by(Subject.name)
    if not include_inactive:
        statement = statement.where(Subject.is_active.is_(True))
    return [SubjectResponse.model_validate(row) for row in db.scalars(statement).all()]


def create_subject(db: Session, actor: User, payload: SubjectCreate) -> SubjectResponse:
    row = Subject(**payload.model_dump())
    try:
        db.add(row)
        db.flush()
        record_school_audit(db, actor.id, "subject", row.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Subject code is already in use") from None
    db.refresh(row)
    return SubjectResponse.model_validate(row)


def update_subject(
    db: Session, actor: User, subject_id: UUID, payload: SubjectUpdate
) -> SubjectResponse:
    subject = db.scalar(select(Subject).where(Subject.id == subject_id).with_for_update())
    if subject is None:
        raise _not_found("Subject not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Provide at least one non-null subject change",
        )
    if ("name" in changes or "code" in changes) and (
        db.scalar(select(TeachingAssignment.id).where(TeachingAssignment.subject_id == subject.id))
        or db.scalar(select(ExamSubject.id).where(ExamSubject.subject_id == subject.id))
    ):
        raise _conflict(
            "Referenced subjects can only be deactivated; historical records are retained"
        )
    for field, value in changes.items():
        setattr(subject, field, value)
    record_school_audit(
        db, actor.id, "subject", subject.id, "updated", {"changed_fields": len(changes)}
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Subject code is already in use") from None
    db.refresh(subject)
    return SubjectResponse.model_validate(subject)


def list_teaching_assignments(
    db: Session,
    actor: User,
    academic_year_id: UUID | None,
    section_id: UUID | None,
    limit: int,
    offset: int,
) -> list[TeachingAssignmentResponse]:
    statement = _assignment_query().order_by(
        TeachingAssignment.academic_year_id,
        TeachingAssignment.section_id,
        TeachingAssignment.subject_id,
    )
    if actor.role == UserRole.TEACHER:
        statement = statement.where(TeachingAssignment.teacher_id == _get_teacher_id(db, actor.id))
    if academic_year_id:
        statement = statement.where(TeachingAssignment.academic_year_id == academic_year_id)
    if section_id:
        statement = statement.where(TeachingAssignment.section_id == section_id)
    rows = db.scalars(statement.offset(offset).limit(limit)).all()
    return [TeachingAssignmentResponse.model_validate(row) for row in rows]


def create_teaching_assignment(
    db: Session, actor: User, payload: TeachingAssignmentCreate
) -> TeachingAssignmentResponse:
    year = db.scalar(select(AcademicYear).where(AcademicYear.id == payload.academic_year_id))
    section = db.scalar(select(Section).where(Section.id == payload.section_id))
    subject = db.scalar(select(Subject).where(Subject.id == payload.subject_id))
    teacher = db.scalar(
        select(Teacher)
        .join(StaffMember, StaffMember.id == Teacher.staff_member_id)
        .where(Teacher.id == payload.teacher_id, StaffMember.status == "ACTIVE")
    )
    if year is None or section is None:
        raise _not_found("Academic year or section not found")
    if subject is None or not subject.is_active:
        raise _http_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Subject must be active")
    if teacher is None:
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Teacher must have an active staff profile"
        )
    if not db.scalar(
        select(Enrollment.id).where(
            Enrollment.academic_year_id == year.id,
            Enrollment.section_id == section.id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
    ):
        raise _conflict("The section has no active enrollments in this academic year")
    row = TeachingAssignment(**payload.model_dump())
    try:
        db.add(row)
        db.flush()
        record_school_audit(db, actor.id, "teaching_assignment", row.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "This section already has a teacher assigned to that subject and year"
        ) from None
    row = db.scalar(_assignment_query().where(TeachingAssignment.id == row.id))
    return TeachingAssignmentResponse.model_validate(row)


def _year_for_session(db: Session, section_id: UUID, session_date: date) -> UUID:
    year_id = db.scalar(
        select(Enrollment.academic_year_id)
        .join(AcademicYear, AcademicYear.id == Enrollment.academic_year_id)
        .where(
            Enrollment.section_id == section_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
            AcademicYear.start_date <= session_date,
            AcademicYear.end_date >= session_date,
        )
        .limit(1)
    )
    if year_id is None:
        raise _conflict("No active enrollment matches this section and academic date")
    return year_id


def get_attendance_for_section(
    db: Session, actor: User, section_id: UUID, session_date: date
) -> list[AttendanceResponse]:
    year_id = _year_for_session(db, section_id, session_date)
    _assert_academic_access(db, actor, section_id, year_id)
    rows = db.scalars(
        _attendance_query()
        .join(Enrollment, Enrollment.id == AttendanceRecord.enrollment_id)
        .where(
            Enrollment.section_id == section_id,
            Enrollment.academic_year_id == year_id,
            AttendanceRecord.session_date == session_date,
        )
        .order_by(Enrollment.roll_number)
    ).all()
    return [AttendanceResponse.model_validate(row) for row in rows]


def mark_attendance(
    db: Session, actor: User, payload: AttendanceBulkInput
) -> list[AttendanceResponse]:
    year_id = _year_for_session(db, payload.section_id, payload.session_date)
    _assert_academic_access(db, actor, payload.section_id, year_id)
    enrollments = {
        row.id: row
        for row in db.scalars(
            select(Enrollment).where(
                Enrollment.id.in_([item.enrollment_id for item in payload.records]),
                Enrollment.section_id == payload.section_id,
                Enrollment.academic_year_id == year_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        ).all()
    }
    if len(enrollments) != len(payload.records):
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Every attendance record must belong to an active enrollment in the selected section",
        )
    for item in payload.records:
        row = db.scalar(
            select(AttendanceRecord).where(
                AttendanceRecord.enrollment_id == item.enrollment_id,
                AttendanceRecord.session_date == payload.session_date,
            )
        )
        if row is None:
            row = AttendanceRecord(
                enrollment_id=item.enrollment_id,
                session_date=payload.session_date,
                status=item.status.value,
                remarks=item.remarks,
                marked_by=actor.id,
            )
            db.add(row)
        else:
            row.status = item.status.value
            row.remarks = item.remarks
            row.marked_by = actor.id
    try:
        db.flush()
        record_school_audit(
            db,
            actor.id,
            "attendance",
            payload.section_id,
            "marked",
            {"date": payload.session_date.isoformat(), "record_count": len(payload.records)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Attendance changed concurrently; reload and submit again") from None
    return get_attendance_for_section(db, actor, payload.section_id, payload.session_date)


def list_section_enrollments(
    db: Session, actor: User, section_id: UUID, academic_year_id: UUID
) -> list[EnrollmentSummary]:
    _assert_academic_access(db, actor, section_id, academic_year_id)
    rows = db.scalars(
        select(Enrollment)
        .where(
            Enrollment.section_id == section_id,
            Enrollment.academic_year_id == academic_year_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        .options(selectinload(Enrollment.student))
        .order_by(Enrollment.roll_number)
    ).all()
    return [EnrollmentSummary.model_validate(row) for row in rows]


def get_my_attendance(
    db: Session, actor: User, student_id: UUID | None, limit: int, offset: int
) -> list[MyAttendanceResponse]:
    student_ids = _student_access_ids(db, actor, student_id)
    rows = db.scalars(
        select(AttendanceRecord)
        .join(Enrollment, Enrollment.id == AttendanceRecord.enrollment_id)
        .options(
            selectinload(AttendanceRecord.enrollment).selectinload(Enrollment.student),
            selectinload(AttendanceRecord.enrollment).selectinload(Enrollment.academic_year),
            selectinload(AttendanceRecord.enrollment).selectinload(Enrollment.section),
        )
        .where(Enrollment.student_id.in_(student_ids))
        .order_by(AttendanceRecord.session_date.desc(), Enrollment.student_id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        MyAttendanceResponse(
            student=row.enrollment.student,
            session_date=row.session_date,
            status=row.status,
            remarks=row.remarks,
            academic_year=row.enrollment.academic_year,
            section=row.enrollment.section,
        )
        for row in rows
    ]


def create_examination(db: Session, actor: User, payload: ExaminationCreate) -> ExaminationResponse:
    year = db.scalar(select(AcademicYear).where(AcademicYear.id == payload.academic_year_id))
    section = db.scalar(select(Section).where(Section.id == payload.section_id))
    if year is None or section is None:
        raise _not_found("Academic year or section not found")
    if payload.starts_on < year.start_date or payload.ends_on > year.end_date:
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Examination dates must fall within the selected academic year",
        )
    if not db.scalar(
        select(Enrollment.id).where(
            Enrollment.academic_year_id == year.id,
            Enrollment.section_id == section.id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
    ):
        raise _conflict("The selected section has no active enrollments")
    _assert_academic_access(db, actor, section.id, year.id)
    subject_ids = [item.subject_id for item in payload.subjects]
    active_subjects = set(
        db.scalars(
            select(Subject.id).where(Subject.id.in_(subject_ids), Subject.is_active.is_(True))
        ).all()
    )
    if active_subjects != set(subject_ids):
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "All examination subjects must be active"
        )
    if actor.role == UserRole.TEACHER:
        teacher_id = _get_teacher_id(db, actor.id)
        assigned = set(
            db.scalars(
                select(TeachingAssignment.subject_id).where(
                    TeachingAssignment.teacher_id == teacher_id,
                    TeachingAssignment.academic_year_id == year.id,
                    TeachingAssignment.section_id == section.id,
                    TeachingAssignment.subject_id.in_(subject_ids),
                )
            ).all()
        )
        if assigned != set(subject_ids):
            raise _http_error(
                status.HTTP_403_FORBIDDEN,
                "Teachers can create exams only for subjects assigned to them",
            )
    exam = Examination(
        academic_year_id=year.id,
        section_id=section.id,
        name=payload.name,
        starts_on=payload.starts_on,
        ends_on=payload.ends_on,
        status=ExamStatus.DRAFT.value,
        created_by=actor.id,
    )
    exam_subjects = [
        ExamSubject(
            subject_id=item.subject_id,
            exam_date=item.exam_date,
            max_marks=item.max_marks,
            passing_marks=item.passing_marks,
        )
        for item in payload.subjects
    ]
    try:
        db.add(exam)
        db.flush()
        for item in exam_subjects:
            item.examination_id = exam.id
        db.add_all(exam_subjects)
        record_school_audit(db, actor.id, "examination", exam.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "An examination with this name already exists for the section and year"
        ) from None
    return ExaminationResponse.model_validate(
        db.scalar(_examination_query().where(Examination.id == exam.id))
    )


def list_examinations(
    db: Session, actor: User, section_id: UUID | None, limit: int, offset: int
) -> list[ExaminationResponse]:
    statement = _examination_query().order_by(Examination.starts_on.desc(), Examination.name)
    if section_id is not None:
        statement = statement.where(Examination.section_id == section_id)
    if actor.role == UserRole.TEACHER:
        teacher_id = _get_teacher_id(db, actor.id)
        statement = statement.where(
            Examination.section_id.in_(
                select(TeachingAssignment.section_id).where(
                    TeachingAssignment.teacher_id == teacher_id,
                    TeachingAssignment.academic_year_id == Examination.academic_year_id,
                )
            )
        )
    rows = db.scalars(statement.offset(offset).limit(limit)).all()
    return [ExaminationResponse.model_validate(row) for row in rows]


def record_marks(
    db: Session, actor: User, examination_id: UUID, payload: MarksBulkInput
) -> list[StudentMarkResponse]:
    exam = db.scalar(_examination_query().where(Examination.id == examination_id).with_for_update())
    if exam is None:
        raise _not_found("Examination not found")
    if exam.status != ExamStatus.DRAFT.value:
        raise _conflict("Published examination results cannot be changed")
    exam_subject = db.scalar(
        select(ExamSubject).where(
            ExamSubject.id == payload.exam_subject_id,
            ExamSubject.examination_id == exam.id,
        )
    )
    if exam_subject is None:
        raise _not_found("Examination subject not found")
    _assert_academic_access(db, actor, exam.section_id, exam.academic_year_id)
    if actor.role == UserRole.TEACHER and not db.scalar(
        select(TeachingAssignment.id).where(
            TeachingAssignment.teacher_id == _get_teacher_id(db, actor.id),
            TeachingAssignment.section_id == exam.section_id,
            TeachingAssignment.academic_year_id == exam.academic_year_id,
            TeachingAssignment.subject_id == exam_subject.subject_id,
        )
    ):
        raise _http_error(
            status.HTTP_403_FORBIDDEN, "You are not assigned to this examination subject"
        )
    enrollment_ids = [row.enrollment_id for row in payload.marks]
    enrollments = {
        row.id: row
        for row in db.scalars(
            select(Enrollment).where(
                Enrollment.id.in_(enrollment_ids),
                Enrollment.section_id == exam.section_id,
                Enrollment.academic_year_id == exam.academic_year_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        ).all()
    }
    if len(enrollments) != len(payload.marks):
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Marks must belong to active students in this examination section",
        )
    for item in payload.marks:
        if item.marks_obtained > Decimal(exam_subject.max_marks):
            raise _http_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Marks obtained cannot exceed the subject maximum",
            )
        row = db.scalar(
            select(StudentMark).where(
                StudentMark.exam_subject_id == exam_subject.id,
                StudentMark.enrollment_id == item.enrollment_id,
            )
        )
        if row is None:
            row = StudentMark(
                exam_subject_id=exam_subject.id,
                enrollment_id=item.enrollment_id,
                marks_obtained=item.marks_obtained,
                remarks=item.remarks,
                recorded_by=actor.id,
            )
            db.add(row)
        else:
            row.marks_obtained = item.marks_obtained
            row.remarks = item.remarks
            row.recorded_by = actor.id
    try:
        db.flush()
        record_school_audit(
            db,
            actor.id,
            "examination",
            exam.id,
            "marks_recorded",
            {"exam_subject_id": str(exam_subject.id), "record_count": len(payload.marks)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Marks changed concurrently; reload and submit again") from None
    rows = db.scalars(
        select(StudentMark)
        .where(StudentMark.exam_subject_id == exam_subject.id)
        .options(
            selectinload(StudentMark.enrollment).selectinload(Enrollment.student),
        )
        .order_by(StudentMark.enrollment_id)
    ).all()
    return [StudentMarkResponse.model_validate(row) for row in rows]


def get_exam_marks(
    db: Session, actor: User, examination_id: UUID, exam_subject_id: UUID
) -> list[StudentMarkResponse]:
    exam = db.scalar(_examination_query().where(Examination.id == examination_id))
    if exam is None:
        raise _not_found("Examination not found")
    subject = db.scalar(
        select(ExamSubject).where(
            ExamSubject.id == exam_subject_id,
            ExamSubject.examination_id == exam.id,
        )
    )
    if subject is None:
        raise _not_found("Examination subject not found")
    _assert_academic_access(db, actor, exam.section_id, exam.academic_year_id)
    if actor.role == UserRole.TEACHER and not db.scalar(
        select(TeachingAssignment.id).where(
            TeachingAssignment.teacher_id == _get_teacher_id(db, actor.id),
            TeachingAssignment.section_id == exam.section_id,
            TeachingAssignment.academic_year_id == exam.academic_year_id,
            TeachingAssignment.subject_id == subject.subject_id,
        )
    ):
        raise _http_error(status.HTTP_403_FORBIDDEN, "You are not assigned to this subject")
    rows = db.scalars(
        select(StudentMark)
        .where(StudentMark.exam_subject_id == subject.id)
        .options(selectinload(StudentMark.enrollment).selectinload(Enrollment.student))
        .order_by(StudentMark.enrollment_id)
    ).all()
    return [StudentMarkResponse.model_validate(row) for row in rows]


def publish_examination(db: Session, actor: User, examination_id: UUID) -> ExaminationResponse:
    exam = db.scalar(_examination_query().where(Examination.id == examination_id).with_for_update())
    if exam is None:
        raise _not_found("Examination not found")
    if exam.status == ExamStatus.PUBLISHED.value:
        return ExaminationResponse.model_validate(exam)
    subject_ids = list(
        db.scalars(select(ExamSubject.id).where(ExamSubject.examination_id == exam.id)).all()
    )
    enrollment_ids = list(
        db.scalars(
            select(Enrollment.id).where(
                Enrollment.section_id == exam.section_id,
                Enrollment.academic_year_id == exam.academic_year_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        ).all()
    )
    if not subject_ids or not enrollment_ids:
        raise _conflict("An examination needs subjects and active enrollments before publication")
    for exam_subject_id in subject_ids:
        marked = set(
            db.scalars(
                select(StudentMark.enrollment_id).where(
                    StudentMark.exam_subject_id == exam_subject_id,
                    StudentMark.enrollment_id.in_(enrollment_ids),
                )
            ).all()
        )
        if marked != set(enrollment_ids):
            raise _conflict("Every active student must have marks recorded before publication")
    exam.status = ExamStatus.PUBLISHED.value
    exam.published_at = datetime.now(timezone.utc)
    record_school_audit(db, actor.id, "examination", exam.id, "published")
    db.commit()
    return ExaminationResponse.model_validate(
        db.scalar(_examination_query().where(Examination.id == exam.id))
    )


def my_exam_results(db: Session, actor: User, student_id: UUID | None) -> list[ExamResultResponse]:
    student_ids = _student_access_ids(db, actor, student_id)
    enrollments = db.scalars(
        select(Enrollment)
        .where(
            Enrollment.student_id.in_(student_ids),
            Enrollment.status.in_(
                [EnrollmentStatus.ACTIVE.value, EnrollmentStatus.COMPLETED.value]
            ),
        )
        .options(
            selectinload(Enrollment.student),
            selectinload(Enrollment.academic_year),
        )
        .order_by(Enrollment.academic_year_id.desc())
    ).all()
    results: list[ExamResultResponse] = []
    for enrollment in enrollments:
        exams = db.scalars(
            _examination_query()
            .where(
                Examination.section_id == enrollment.section_id,
                Examination.academic_year_id == enrollment.academic_year_id,
                Examination.status == ExamStatus.PUBLISHED.value,
            )
            .order_by(Examination.starts_on)
        ).all()
        for exam in exams:
            subjects = db.scalars(
                select(ExamSubject)
                .where(ExamSubject.examination_id == exam.id)
                .options(selectinload(ExamSubject.subject))
                .order_by(ExamSubject.exam_date, ExamSubject.subject_id)
            ).all()
            result_subjects: list[ExamResultSubject] = []
            for subject in subjects:
                mark = db.scalar(
                    select(StudentMark).where(
                        StudentMark.exam_subject_id == subject.id,
                        StudentMark.enrollment_id == enrollment.id,
                    )
                )
                obtained = mark.marks_obtained if mark is not None else None
                result_subjects.append(
                    ExamResultSubject(
                        subject=subject.subject,
                        exam_date=subject.exam_date,
                        marks_obtained=obtained,
                        max_marks=subject.max_marks,
                        passing_marks=subject.passing_marks,
                        passed=(
                            obtained >= Decimal(subject.passing_marks)
                            if obtained is not None
                            else None
                        ),
                    )
                )
            results.append(
                ExamResultResponse(
                    examination_id=exam.id,
                    examination_name=exam.name,
                    academic_year=exam.academic_year,
                    student=enrollment.student,
                    subjects=result_subjects,
                )
            )
    return results


def _get_assignment(db: Session, assignment_id: UUID) -> TeachingAssignment:
    assignment = db.scalar(_assignment_query().where(TeachingAssignment.id == assignment_id))
    if assignment is None:
        raise _not_found("Teaching assignment not found")
    return assignment


def _assert_schedule_conflict(
    db: Session,
    assignment: TeachingAssignment,
    day: int,
    start: time,
    end: time,
    exclude_id: UUID | None = None,
) -> None:
    statement = (
        select(TimetableEntry.id)
        .join(
            TeachingAssignment,
            TeachingAssignment.id == TimetableEntry.teaching_assignment_id,
        )
        .where(
            TeachingAssignment.academic_year_id == assignment.academic_year_id,
            TimetableEntry.day_of_week == day,
            TimetableEntry.starts_at < end,
            TimetableEntry.ends_at > start,
            or_(
                TeachingAssignment.section_id == assignment.section_id,
                TeachingAssignment.teacher_id == assignment.teacher_id,
            ),
        )
    )
    if exclude_id is not None:
        statement = statement.where(TimetableEntry.id != exclude_id)
    conflict = db.scalar(statement.limit(1))
    if conflict is not None:
        raise _conflict("This time overlaps an existing class or teacher timetable entry")


def list_timetable(
    db: Session, actor: User, section_id: UUID | None, student_id: UUID | None
) -> list[TimetableResponse]:
    statement = _timetable_query().join(
        TeachingAssignment,
        TeachingAssignment.id == TimetableEntry.teaching_assignment_id,
    )
    if actor.role in ADMIN_ROLES:
        if section_id:
            statement = statement.where(TeachingAssignment.section_id == section_id)
    elif actor.role == UserRole.TEACHER:
        teacher_id = _get_teacher_id(db, actor.id)
        statement = statement.where(TeachingAssignment.teacher_id == teacher_id)
        if section_id:
            statement = statement.where(TeachingAssignment.section_id == section_id)
    elif actor.role in (UserRole.STUDENT, UserRole.PARENT):
        student_ids = _student_access_ids(db, actor, student_id)
        section_ids = select(Enrollment.section_id).where(
            Enrollment.student_id.in_(student_ids),
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
            Enrollment.academic_year_id
            == select(AcademicYear.id).where(AcademicYear.is_current.is_(True)).scalar_subquery(),
        )
        statement = statement.where(TeachingAssignment.section_id.in_(section_ids))
        if section_id:
            statement = statement.where(TeachingAssignment.section_id == section_id)
    else:
        raise _http_error(status.HTTP_403_FORBIDDEN, "Timetable access is restricted")
    rows = (
        db.scalars(
            statement.order_by(
                TimetableEntry.day_of_week,
                TimetableEntry.starts_at,
                TeachingAssignment.section_id,
            )
        )
        .unique()
        .all()
    )
    return [TimetableResponse.model_validate(row) for row in rows]


def create_timetable_entry(db: Session, actor: User, payload: TimetableCreate) -> TimetableResponse:
    assignment = _get_assignment(db, payload.teaching_assignment_id)
    _lock_schedule_scope(db, assignment)
    _assert_schedule_conflict(
        db, assignment, payload.day_of_week, payload.starts_at, payload.ends_at
    )
    row = TimetableEntry(**payload.model_dump())
    try:
        db.add(row)
        db.flush()
        record_school_audit(db, actor.id, "timetable_entry", row.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("This class already has an entry at that time") from None
    return TimetableResponse.model_validate(
        db.scalar(_timetable_query().where(TimetableEntry.id == row.id))
    )


def _lock_schedule_scope(db: Session, assignment: TeachingAssignment) -> None:
    db.scalar(select(Teacher).where(Teacher.id == assignment.teacher_id).with_for_update())
    db.scalar(select(Section).where(Section.id == assignment.section_id).with_for_update())


def update_timetable_entry(
    db: Session, actor: User, entry_id: UUID, payload: TimetableUpdate
) -> TimetableResponse:
    row = db.scalar(select(TimetableEntry).where(TimetableEntry.id == entry_id).with_for_update())
    if row is None:
        raise _not_found("Timetable entry not found")
    assignment = _get_assignment(db, row.teaching_assignment_id)
    _lock_schedule_scope(db, assignment)
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for key, value in changes.items() if key != "room"):
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Provide non-null timetable changes"
        )
    day = changes.get("day_of_week", row.day_of_week)
    start = changes.get("starts_at", row.starts_at)
    end = changes.get("ends_at", row.ends_at)
    if end <= start:
        raise _http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Class end time must be after start time"
        )
    _assert_schedule_conflict(db, assignment, day, start, end, exclude_id=row.id)
    for field, value in changes.items():
        setattr(row, field, value)
    record_school_audit(
        db, actor.id, "timetable_entry", row.id, "updated", {"changed_fields": len(changes)}
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Timetable entry conflicts with an existing class") from None
    return TimetableResponse.model_validate(
        db.scalar(_timetable_query().where(TimetableEntry.id == row.id))
    )


def delete_timetable_entry(db: Session, actor: User, entry_id: UUID) -> None:
    row = db.scalar(select(TimetableEntry).where(TimetableEntry.id == entry_id).with_for_update())
    if row is None:
        raise _not_found("Timetable entry not found")
    record_school_audit(db, actor.id, "timetable_entry", row.id, "deleted")
    db.delete(row)
    db.commit()


def list_notifications(
    db: Session, actor: User, unread_only: bool, limit: int, offset: int
) -> list[NotificationResponse]:
    statement = select(InAppNotification).where(InAppNotification.recipient_id == actor.id)
    if unread_only:
        statement = statement.where(InAppNotification.read_at.is_(None))
    rows = db.scalars(
        statement.order_by(InAppNotification.created_at.desc(), InAppNotification.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [NotificationResponse.model_validate(row) for row in rows]


def mark_notification_read(db: Session, actor: User, notification_id: UUID) -> NotificationResponse:
    row = db.scalar(
        select(InAppNotification).where(
            InAppNotification.id == notification_id,
            InAppNotification.recipient_id == actor.id,
        )
    )
    if row is None:
        raise _not_found("Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return NotificationResponse.model_validate(row)


def _notification_recipient_ids(
    db: Session, section_id: UUID, audience: NotificationAudience
) -> set[UUID]:
    student_user_ids = (
        select(Student.user_id)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .where(
            Enrollment.section_id == section_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
            Student.user_id.is_not(None),
        )
    )
    if audience == NotificationAudience.STUDENTS:
        return set(
            db.scalars(
                select(User.id).where(
                    User.id.in_(student_user_ids),
                    User.is_active.is_(True),
                )
            ).all()
        )
    parent_user_ids = (
        select(Parent.user_id)
        .join(StudentGuardian, StudentGuardian.parent_id == Parent.id)
        .join(Enrollment, Enrollment.student_id == StudentGuardian.student_id)
        .where(
            Enrollment.section_id == section_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
            StudentGuardian.ended_at.is_(None),
        )
    )
    return set(
        db.scalars(
            select(User.id).where(
                User.id.in_(parent_user_ids),
                User.is_active.is_(True),
            )
        ).all()
    )


def broadcast_notification(
    db: Session, actor: User, payload: NotificationBroadcastCreate
) -> NotificationBroadcastResponse:
    year_id = db.scalar(
        select(Enrollment.academic_year_id)
        .join(AcademicYear, AcademicYear.id == Enrollment.academic_year_id)
        .where(
            Enrollment.section_id == payload.section_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
            AcademicYear.is_current.is_(True),
        )
        .limit(1)
    )
    if year_id is None:
        raise _conflict("The section has no active enrollment in the current academic year")
    _assert_academic_access(db, actor, payload.section_id, year_id)
    recipients = _notification_recipient_ids(db, payload.section_id, payload.audience)
    if not recipients:
        raise _conflict("There are no active recipients in this section for the selected audience")
    rows = [
        InAppNotification(
            recipient_id=recipient_id,
            sender_id=actor.id,
            category=payload.category.value,
            title=payload.title,
            body=payload.body,
        )
        for recipient_id in recipients
    ]
    db.add_all(rows)
    db.flush()
    record_school_audit(
        db,
        actor.id,
        "notification_broadcast",
        payload.section_id,
        "created",
        {"audience": payload.audience.value, "recipient_count": len(rows)},
    )
    db.commit()
    return NotificationBroadcastResponse(
        recipient_count=len(rows),
        notifications=[NotificationResponse.model_validate(row) for row in rows],
    )
