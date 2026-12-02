from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

PositivePaise = Annotated[StrictInt, Field(gt=0)]


class PaymentInvoiceAllocationInput(BaseModel):
    invoice_id: UUID
    amount: PositivePaise


class PaymentOrderCreate(BaseModel):
    allocations: list[PaymentInvoiceAllocationInput] = Field(min_length=1, max_length=50)
    idempotency_key: str = Field(min_length=16, max_length=128)

    @field_validator("idempotency_key")
    @classmethod
    def trim_idempotency_key(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Idempotency key is required")
        return result

    @model_validator(mode="after")
    def validate_unique_invoices(self) -> "PaymentOrderCreate":
        invoice_ids = [item.invoice_id for item in self.allocations]
        if len(invoice_ids) != len(set(invoice_ids)):
            raise ValueError("Each invoice can appear only once")
        return self


class PaymentAllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_id: UUID
    invoice_number: str
    amount_allocated: int


class PaymentAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    razorpay_payment_id: str | None
    status: str
    failure_reason: str | None
    created_at: datetime


class PaymentOrderResponse(BaseModel):
    payment_id: UUID
    order_id: str
    key_id: str
    amount: int
    currency: Literal["INR"]
    status: str


class PaymentVerifyInput(BaseModel):
    razorpay_payment_id: str = Field(min_length=1, max_length=64)
    razorpay_signature: str = Field(min_length=64, max_length=64)


class PaymentResponse(BaseModel):
    id: UUID
    student_id: UUID
    amount: int
    currency: Literal["INR"]
    payment_method: str
    razorpay_order_id: str | None
    razorpay_payment_id: str | None
    status: str
    paid_at: datetime | None
    created_at: datetime
    receipt_number: str | None
    allocations: list[PaymentAllocationResponse]
    attempts: list[PaymentAttemptResponse]


class RefundAllocationInput(BaseModel):
    payment_allocation_id: UUID
    amount: PositivePaise


class RefundCreate(BaseModel):
    allocations: list[RefundAllocationInput] = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=1, max_length=300)
    idempotency_key: str = Field(min_length=16, max_length=128)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Refund reason is required")
        return result

    @field_validator("idempotency_key")
    @classmethod
    def trim_idempotency_key(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Idempotency key is required")
        return result

    @model_validator(mode="after")
    def validate_unique_allocations(self) -> "RefundCreate":
        allocation_ids = [item.payment_allocation_id for item in self.allocations]
        if len(allocation_ids) != len(set(allocation_ids)):
            raise ValueError("Each payment allocation can appear only once")
        return self


class RefundAllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_allocation_id: UUID
    amount: int


class RefundResponse(BaseModel):
    id: UUID
    payment_id: UUID
    amount: int
    status: str
    reason: str
    created_at: datetime
    allocations: list[RefundAllocationResponse]


class WebhookAcknowledgement(BaseModel):
    status: Literal["accepted", "duplicate"]
