from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.school_features import AttendanceStatus, ExamStatus, NotificationAudience


class AttributeSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TeacherInput(BaseModel):
    specialization: str | None = Field(default=None, max_length=160)


class StaffCreate(BaseModel):
    user_id: UUID
    employee_number: str = Field(min_length=1, max_length=48)
    designation: str = Field(min_length=1, max_length=120)
    joined_on: date
    specialization: str | None = Field(default=None, max_length=160)

    @field_validator("employee_number", "designation")
    @classmethod
    def trim_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required")
        return cleaned


class StaffUpdate(BaseModel):
    employee_number: str | None = Field(default=None, min_length=1, max_length=48)
    designation: str | None = Field(default=None, min_length=1, max_length=120)
    joined_on: date | None = None
    status: str | None = Field(default=None, pattern="^(ACTIVE|INACTIVE)$")
    specialization: str | None = Field(default=None, max_length=160)

    @field_validator("employee_number", "designation")
    @classmethod
    def trim_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank")
        return cleaned


class StaffResponse(AttributeSchema):
    id: UUID
    user_id: UUID
    employee_number: str
    designation: str
    joined_on: date
    status: str
    user: "UserSummary"
    teacher_profile: "TeacherResponse | None"


class UserSummary(AttributeSchema):
    id: UUID
    name: str
    email: str
    role: str


class StaffCandidate(AttributeSchema):
    id: UUID
    name: str
    email: str
    role: str


class TeacherResponse(AttributeSchema):
    id: UUID
    specialization: str | None


class SubjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=32)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject name is required")
        return cleaned

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Subject code is required")
        return cleaned


class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, min_length=1, max_length=32)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject name is required")
        return cleaned

    @field_validator("code")
    @classmethod
    def normalize_optional_code(cls, value: str | None) -> str | None:
        return value.strip().upper() or None if value is not None else None


class SubjectResponse(AttributeSchema):
    id: UUID
    name: str
    code: str
    is_active: bool


class TeachingAssignmentCreate(BaseModel):
    academic_year_id: UUID
    section_id: UUID
    subject_id: UUID
    teacher_id: UUID


class TeachingAssignmentResponse(AttributeSchema):
    id: UUID
    academic_year_id: UUID
    section_id: UUID
    subject_id: UUID
    teacher_id: UUID
    academic_year: "AcademicYearSummary"
    section: "SectionSummary"
    subject: SubjectResponse
    teacher: TeacherResponse


class AcademicYearSummary(AttributeSchema):
    id: UUID
    name: str


class SectionSummary(AttributeSchema):
    id: UUID
    name: str
    class_id: UUID


class AttendanceMarkInput(BaseModel):
    enrollment_id: UUID
    status: AttendanceStatus
    remarks: str | None = Field(default=None, max_length=300)

    @field_validator("remarks")
    @classmethod
    def trim_remarks(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class AttendanceBulkInput(BaseModel):
    section_id: UUID
    session_date: date
    records: list[AttendanceMarkInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_enrollments(self) -> "AttendanceBulkInput":
        ids = [row.enrollment_id for row in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("Each enrollment can appear only once in an attendance submission")
        return self


class AttendanceResponse(AttributeSchema):
    id: UUID
    enrollment_id: UUID
    session_date: date
    status: AttendanceStatus
    remarks: str | None
    marked_by: UUID
    enrollment: "EnrollmentSummary"


class EnrollmentSummary(AttributeSchema):
    id: UUID
    student_id: UUID
    academic_year_id: UUID
    section_id: UUID
    roll_number: str
    student: "StudentSummary"


class StudentSummary(AttributeSchema):
    id: UUID
    admission_number: str
    first_name: str
    last_name: str


class MyAttendanceResponse(BaseModel):
    student: StudentSummary
    session_date: date
    status: AttendanceStatus
    remarks: str | None
    academic_year: AcademicYearSummary
    section: SectionSummary


class ExamSubjectInput(BaseModel):
    subject_id: UUID
    exam_date: date
    max_marks: int = Field(gt=0, le=100000)
    passing_marks: int = Field(ge=0, le=100000)

    @model_validator(mode="after")
    def passing_within_maximum(self) -> "ExamSubjectInput":
        if self.passing_marks > self.max_marks:
            raise ValueError("Passing marks cannot exceed maximum marks")
        return self


class ExaminationCreate(BaseModel):
    academic_year_id: UUID
    section_id: UUID
    name: str = Field(min_length=1, max_length=120)
    starts_on: date
    ends_on: date
    subjects: list[ExamSubjectInput] = Field(min_length=1, max_length=40)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Examination name is required")
        return cleaned

    @model_validator(mode="after")
    def validate_subjects_and_dates(self) -> "ExaminationCreate":
        if self.ends_on < self.starts_on:
            raise ValueError("Examination end date must not precede its start date")
        if any(
            row.exam_date < self.starts_on or row.exam_date > self.ends_on for row in self.subjects
        ):
            raise ValueError("Each subject exam date must fall within the examination dates")
        ids = [row.subject_id for row in self.subjects]
        if len(ids) != len(set(ids)):
            raise ValueError("Each subject can appear only once in an examination")
        return self


class StudentMarkInput(BaseModel):
    enrollment_id: UUID
    marks_obtained: Decimal = Field(ge=0, max_digits=7, decimal_places=2)
    remarks: str | None = Field(default=None, max_length=300)

    @field_validator("remarks")
    @classmethod
    def trim_mark_remarks(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class MarksBulkInput(BaseModel):
    exam_subject_id: UUID
    marks: list[StudentMarkInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_enrollments(self) -> "MarksBulkInput":
        ids = [row.enrollment_id for row in self.marks]
        if len(ids) != len(set(ids)):
            raise ValueError("Each student can appear only once in a marks submission")
        return self


class StudentMarkResponse(AttributeSchema):
    id: UUID
    exam_subject_id: UUID
    enrollment_id: UUID
    marks_obtained: Decimal
    remarks: str | None
    enrollment: EnrollmentSummary


class ExamSubjectResponse(AttributeSchema):
    id: UUID
    subject_id: UUID
    exam_date: date
    max_marks: int
    passing_marks: int
    subject: SubjectResponse


class ExaminationResponse(AttributeSchema):
    id: UUID
    academic_year_id: UUID
    section_id: UUID
    name: str
    starts_on: date
    ends_on: date
    status: ExamStatus
    published_at: datetime | None
    academic_year: AcademicYearSummary
    section: SectionSummary
    exam_subjects: list[ExamSubjectResponse]


class ExamResultSubject(BaseModel):
    subject: SubjectResponse
    exam_date: date
    marks_obtained: Decimal | None
    max_marks: int
    passing_marks: int
    passed: bool | None


class ExamResultResponse(BaseModel):
    examination_id: UUID
    examination_name: str
    academic_year: AcademicYearSummary
    student: StudentSummary
    subjects: list[ExamResultSubject]


class TimetableCreate(BaseModel):
    teaching_assignment_id: UUID
    day_of_week: int = Field(ge=0, le=6)
    starts_at: time
    ends_at: time
    room: str | None = Field(default=None, max_length=80)

    @field_validator("room")
    @classmethod
    def trim_room(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_time(self) -> "TimetableCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("Class end time must be after start time")
        return self


class TimetableUpdate(BaseModel):
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    starts_at: time | None = None
    ends_at: time | None = None
    room: str | None = Field(default=None, max_length=80)


class TimetableResponse(AttributeSchema):
    id: UUID
    teaching_assignment_id: UUID
    day_of_week: int
    starts_at: time
    ends_at: time
    room: str | None
    teaching_assignment: TeachingAssignmentResponse


class NotificationCategory(str, Enum):
    GENERAL = "GENERAL"
    ANNOUNCEMENT = "ANNOUNCEMENT"
    ACADEMIC = "ACADEMIC"


class NotificationBroadcastCreate(BaseModel):
    section_id: UUID
    audience: NotificationAudience
    category: NotificationCategory = NotificationCategory.GENERAL
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("title", "body")
    @classmethod
    def trim_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Notification content cannot be blank")
        return cleaned


class NotificationResponse(AttributeSchema):
    id: UUID
    sender_id: UUID
    category: str
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime


class NotificationBroadcastResponse(BaseModel):
    recipient_count: int
    notifications: list[NotificationResponse]
