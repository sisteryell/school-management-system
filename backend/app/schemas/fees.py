from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from app.models.fees import FeeAdjustmentType, InvoiceStatus

PositivePaise = Annotated[StrictInt, Field(gt=0)]


class FeeCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Fee category name is required")
        return result

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class FeeCategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        result = value.strip()
        if not result:
            raise ValueError("Fee category name is required")
        return result

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class FeeCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    is_active: bool


class FeeStructureItemInput(BaseModel):
    fee_category_id: UUID
    amount: PositivePaise
    description: str | None = Field(default=None, max_length=200)

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class FeeInstallmentInput(BaseModel):
    installment_number: int = Field(strict=True, gt=0)
    name: str = Field(min_length=1, max_length=80)
    due_date: date
    amount: PositivePaise

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Installment name is required")
        return result


class FeeStructureUpsert(BaseModel):
    academic_year_id: UUID
    class_id: UUID
    name: str = Field(min_length=1, max_length=100)
    items: list[FeeStructureItemInput] = Field(min_length=1)
    installments: list[FeeInstallmentInput] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Fee structure name is required")
        return result

    @model_validator(mode="after")
    def validate_totals_and_order(self) -> "FeeStructureUpsert":
        category_ids = [item.fee_category_id for item in self.items]
        installment_numbers = [item.installment_number for item in self.installments]
        if len(category_ids) != len(set(category_ids)):
            raise ValueError("Each fee category can appear only once in a structure")
        if len(installment_numbers) != len(set(installment_numbers)):
            raise ValueError("Installment numbers must be unique")
        if sorted(installment_numbers) != list(range(1, len(installment_numbers) + 1)):
            raise ValueError("Installment numbers must start at 1 and be sequential")
        ordered = sorted(self.installments, key=lambda item: item.installment_number)
        if [item.due_date for item in ordered] != sorted(item.due_date for item in ordered):
            raise ValueError("Installment due dates must be in chronological order")
        if sum(item.amount for item in self.items) != sum(
            installment.amount for installment in self.installments
        ):
            raise ValueError("Fee category items and installments must have the same total")
        return self


class FeeStructureItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    fee_category_id: UUID
    amount: int
    description: str | None
    fee_category: FeeCategoryResponse


class FeeInstallmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    installment_number: int
    name: str
    due_date: date
    amount: int


class FeeStructureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    academic_year_id: UUID
    class_id: UUID
    name: str
    total_amount: int
    is_active: bool
    items: list[FeeStructureItemResponse]
    installments: list[FeeInstallmentResponse]


class FeeStructureActivation(BaseModel):
    is_active: bool


class FeeAssignmentCreate(BaseModel):
    student_id: UUID
    fee_structure_id: UUID


class FeeAdjustmentCreate(BaseModel):
    adjustment_type: FeeAdjustmentType
    amount: PositivePaise
    reason: str = Field(min_length=1, max_length=300)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Adjustment reason is required")
        return result


class FeeAdjustmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_fee_assignment_id: UUID
    invoice_id: UUID | None
    adjustment_type: FeeAdjustmentType
    amount: int
    reason: str
    approved_by: UUID
    created_at: datetime


class FeeAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    academic_year_id: UUID
    fee_structure_id: UUID
    total_amount: int
    discount_amount: int
    net_amount: int
    status: str
    created_at: datetime
    adjustments: list[FeeAdjustmentResponse]


class InvoiceGenerate(BaseModel):
    fee_assignment_id: UUID


class InvoiceCancel(BaseModel):
    reason: str = Field(min_length=1, max_length=300)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Cancellation reason is required")
        return result


class InvoiceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    fee_category_id: UUID
    description: str
    amount: int
    fee_category: FeeCategoryResponse


class InvoiceResponse(BaseModel):
    id: UUID
    invoice_number: str
    student_id: UUID
    fee_assignment_id: UUID
    academic_year_id: UUID
    installment_number: int
    installment_name: str
    issue_date: date
    due_date: date
    total_amount: int
    paid_amount: int
    outstanding_amount: int
    status: InvoiceStatus
    items: list[InvoiceItemResponse]
    adjustments: list[FeeAdjustmentResponse]


class FeeDueStudent(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    admission_number: str
    first_name: str
    last_name: str


class FeeDueResponse(BaseModel):
    student: FeeDueStudent
    invoices: list[InvoiceResponse]
    total_outstanding: int


class FeeStudentOption(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    admission_number: str
    first_name: str
    last_name: str
