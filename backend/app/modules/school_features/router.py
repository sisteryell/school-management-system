from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.db import get_db
from app.models.auth import User, UserRole
from app.schemas.school_features import (
    AttendanceBulkInput,
    AttendanceResponse,
    EnrollmentSummary,
    ExaminationCreate,
    ExaminationResponse,
    ExamResultResponse,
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
from app.services import school_features

router = APIRouter(tags=["additional school features"])
admin_only = require_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN)
academic_staff = require_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.TEACHER)
academic_teacher = require_roles(UserRole.SUPER_ADMIN, UserRole.TEACHER)
timetable_roles = require_roles(
    UserRole.SUPER_ADMIN,
    UserRole.ADMIN,
    UserRole.TEACHER,
    UserRole.PARENT,
    UserRole.STUDENT,
)


@router.get("/staff", response_model=list[StaffResponse])
def list_staff(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[StaffResponse]:
    return school_features.list_staff(db, limit, offset)


@router.get("/staff/candidates", response_model=list[StaffCandidate])
def list_staff_candidates(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[StaffCandidate]:
    return school_features.list_staff_candidates(db, limit, offset)


@router.post("/staff", response_model=StaffResponse, status_code=status.HTTP_201_CREATED)
def create_staff(
    payload: StaffCreate,
    actor: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> StaffResponse:
    return school_features.create_staff(db, actor, payload)


@router.patch("/staff/{staff_id}", response_model=StaffResponse)
def update_staff(
    staff_id: UUID,
    payload: StaffUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> StaffResponse:
    return school_features.update_staff(db, actor, staff_id, payload)


@router.get("/subjects", response_model=list[SubjectResponse])
def list_subjects(
    include_inactive: bool = False,
    _actor: User = Depends(academic_staff),
    db: Session = Depends(get_db),
) -> list[SubjectResponse]:
    return school_features.list_subjects(db, include_inactive)


@router.post("/subjects", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> SubjectResponse:
    return school_features.create_subject(db, actor, payload)


@router.patch("/subjects/{subject_id}", response_model=SubjectResponse)
def update_subject(
    subject_id: UUID,
    payload: SubjectUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> SubjectResponse:
    return school_features.update_subject(db, actor, subject_id, payload)


@router.get(
    "/teaching-assignments",
    response_model=list[TeachingAssignmentResponse],
)
def list_teaching_assignments(
    academic_year_id: UUID | None = None,
    section_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(academic_staff),
    db: Session = Depends(get_db),
) -> list[TeachingAssignmentResponse]:
    return school_features.list_teaching_assignments(
        db, actor, academic_year_id, section_id, limit, offset
    )


@router.post(
    "/teaching-assignments",
    response_model=TeachingAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_teaching_assignment(
    payload: TeachingAssignmentCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> TeachingAssignmentResponse:
    return school_features.create_teaching_assignment(db, actor, payload)


@router.get(
    "/sections/{section_id}/enrollments",
    response_model=list[EnrollmentSummary],
)
def list_section_enrollments(
    section_id: UUID,
    academic_year_id: UUID,
    actor: User = Depends(academic_staff),
    db: Session = Depends(get_db),
) -> list[EnrollmentSummary]:
    return school_features.list_section_enrollments(db, actor, section_id, academic_year_id)


@router.get("/attendance/my", response_model=list[MyAttendanceResponse])
def my_attendance(
    student_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(require_roles(UserRole.PARENT, UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[MyAttendanceResponse]:
    return school_features.get_my_attendance(db, actor, student_id, limit, offset)


@router.get("/attendance", response_model=list[AttendanceResponse])
def section_attendance(
    section_id: UUID,
    session_date: date,
    actor: User = Depends(academic_staff),
    db: Session = Depends(get_db),
) -> list[AttendanceResponse]:
    return school_features.get_attendance_for_section(db, actor, section_id, session_date)


@router.put("/attendance/bulk", response_model=list[AttendanceResponse])
def mark_attendance(
    payload: AttendanceBulkInput,
    actor: User = Depends(academic_teacher),
    db: Session = Depends(get_db),
) -> list[AttendanceResponse]:
    return school_features.mark_attendance(db, actor, payload)


@router.get("/examinations/my-results", response_model=list[ExamResultResponse])
def my_exam_results(
    student_id: UUID | None = None,
    actor: User = Depends(require_roles(UserRole.PARENT, UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[ExamResultResponse]:
    return school_features.my_exam_results(db, actor, student_id)


@router.get("/examinations", response_model=list[ExaminationResponse])
def list_examinations(
    section_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(academic_staff),
    db: Session = Depends(get_db),
) -> list[ExaminationResponse]:
    return school_features.list_examinations(db, actor, section_id, limit, offset)


@router.post(
    "/examinations",
    response_model=ExaminationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_examination(
    payload: ExaminationCreate,
    actor: User = Depends(academic_teacher),
    db: Session = Depends(get_db),
) -> ExaminationResponse:
    return school_features.create_examination(db, actor, payload)


@router.get(
    "/examinations/{examination_id}/marks",
    response_model=list[StudentMarkResponse],
)
def get_exam_marks(
    examination_id: UUID,
    exam_subject_id: UUID,
    actor: User = Depends(academic_staff),
    db: Session = Depends(get_db),
) -> list[StudentMarkResponse]:
    return school_features.get_exam_marks(db, actor, examination_id, exam_subject_id)


@router.put(
    "/examinations/{examination_id}/marks",
    response_model=list[StudentMarkResponse],
)
def record_exam_marks(
    examination_id: UUID,
    payload: MarksBulkInput,
    actor: User = Depends(academic_teacher),
    db: Session = Depends(get_db),
) -> list[StudentMarkResponse]:
    return school_features.record_marks(db, actor, examination_id, payload)


@router.post(
    "/examinations/{examination_id}/publish",
    response_model=ExaminationResponse,
)
def publish_examination(
    examination_id: UUID,
    actor: User = Depends(academic_teacher),
    db: Session = Depends(get_db),
) -> ExaminationResponse:
    return school_features.publish_examination(db, actor, examination_id)


@router.get("/timetable", response_model=list[TimetableResponse])
def list_timetable(
    section_id: UUID | None = None,
    student_id: UUID | None = None,
    actor: User = Depends(timetable_roles),
    db: Session = Depends(get_db),
) -> list[TimetableResponse]:
    return school_features.list_timetable(db, actor, section_id, student_id)


@router.post(
    "/timetable",
    response_model=TimetableResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_timetable_entry(
    payload: TimetableCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> TimetableResponse:
    return school_features.create_timetable_entry(db, actor, payload)


@router.patch("/timetable/{entry_id}", response_model=TimetableResponse)
def update_timetable_entry(
    entry_id: UUID,
    payload: TimetableUpdate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> TimetableResponse:
    return school_features.update_timetable_entry(db, actor, entry_id, payload)


@router.delete("/timetable/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_timetable_entry(
    entry_id: UUID,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Response:
    school_features.delete_timetable_entry(db, actor, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    return school_features.list_notifications(db, actor, unread_only, limit, offset)


@router.patch("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: UUID,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return school_features.mark_notification_read(db, actor, notification_id)


@router.post(
    "/notifications/broadcast",
    response_model=NotificationBroadcastResponse,
    status_code=status.HTTP_201_CREATED,
)
def broadcast_notification(
    payload: NotificationBroadcastCreate,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
) -> NotificationBroadcastResponse:
    return school_features.broadcast_notification(db, actor, payload)
