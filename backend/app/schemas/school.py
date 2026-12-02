from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.school import EnrollmentStatus, StudentStatus
from app.schemas.auth import AuthUser


class AttributeSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AcademicYearCreate(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    start_date: date
    end_date: date
    is_current: bool = False

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Academic year name is required")
        return result

    @model_validator(mode="after")
    def validate_dates(self) -> "AcademicYearCreate":
        if self.end_date <= self.start_date:
            raise ValueError("Academic year end date must be after its start date")
        return self


class AcademicYearUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=32)
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        result = value.strip()
        if not result:
            raise ValueError("Academic year name is required")
        return result


class AcademicYearResponse(AttributeSchema):
    id: UUID
    name: str
    start_date: date
    end_date: date
    is_current: bool


class SchoolClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    display_order: int = Field(default=0, ge=0)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Class name is required")
        return result


class SchoolClassUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        result = value.strip()
        if not result:
            raise ValueError("Class name is required")
        return result


class SchoolClassResponse(AttributeSchema):
    id: UUID
    name: str
    display_order: int
    is_active: bool


class SectionCreate(BaseModel):
    class_id: UUID
    name: str = Field(min_length=1, max_length=32)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Section name is required")
        return result


class SectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=32)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        result = value.strip()
        if not result:
            raise ValueError("Section name is required")
        return result


class SectionResponse(AttributeSchema):
    id: UUID
    class_id: UUID
    name: str
    is_active: bool


class StudentCreate(BaseModel):
    user_id: UUID | None = None
    admission_number: str = Field(min_length=1, max_length=64)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    date_of_birth: date
    gender: str | None = Field(default=None, max_length=24)
    admission_date: date
    status: StudentStatus = StudentStatus.ACTIVE

    @field_validator("admission_number", "first_name", "last_name")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("This field is required")
        return result

    @field_validator("gender")
    @classmethod
    def trim_gender(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def validate_dates(self) -> "StudentCreate":
        if self.date_of_birth >= self.admission_date:
            raise ValueError("Date of birth must be before the admission date")
        return self


class StudentUpdate(BaseModel):
    user_id: UUID | None = None
    admission_number: str | None = Field(default=None, min_length=1, max_length=64)
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=24)
    admission_date: date | None = None
    status: StudentStatus | None = None

    @field_validator("admission_number", "first_name", "last_name")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        result = value.strip()
        if not result:
            raise ValueError("This field cannot be blank")
        return result

    @field_validator("gender")
    @classmethod
    def trim_optional_gender(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class EnrollmentResponse(AttributeSchema):
    id: UUID
    student_id: UUID
    academic_year_id: UUID
    class_id: UUID
    section_id: UUID
    roll_number: str
    status: EnrollmentStatus
    academic_year: AcademicYearResponse
    school_class: SchoolClassResponse
    section: SectionResponse


class StudentResponse(AttributeSchema):
    id: UUID
    admission_number: str
    first_name: str
    last_name: str
    date_of_birth: date
    gender: str | None
    admission_date: date
    status: StudentStatus
    enrollments: list[EnrollmentResponse]


class ParentCreate(BaseModel):
    user_id: UUID
    occupation: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("occupation", "address")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class ParentUpdate(BaseModel):
    occupation: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("occupation", "address")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class ParentResponse(AttributeSchema):
    id: UUID
    user_id: UUID
    occupation: str | None
    address: str | None
    user: AuthUser


class StudentGuardianCreate(BaseModel):
    parent_id: UUID
    relationship: str = Field(min_length=1, max_length=40)
    is_primary: bool = False
    can_pay_fees: bool = False

    @field_validator("relationship")
    @classmethod
    def trim_relationship(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Guardian relationship is required")
        return result


class StudentGuardianResponse(AttributeSchema):
    id: UUID
    student_id: UUID
    parent_id: UUID
    relationship: str
    is_primary: bool
    can_pay_fees: bool
    parent: ParentResponse


class ParentStudentResponse(BaseModel):
    relationship: str
    is_primary: bool
    can_pay_fees: bool
    student: StudentResponse


class EnrollmentCreate(BaseModel):
    student_id: UUID
    academic_year_id: UUID
    class_id: UUID
    section_id: UUID
    roll_number: str = Field(min_length=1, max_length=32)

    @field_validator("roll_number")
    @classmethod
    def trim_roll_number(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Roll number is required")
        return result


class EnrollmentUpdate(BaseModel):
    status: EnrollmentStatus
