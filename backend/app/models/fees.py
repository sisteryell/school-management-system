from datetime import date, datetime
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.school import AcademicYear, SchoolClass, Student


class FeeAdjustmentType(str, Enum):
    DISCOUNT = "DISCOUNT"
    SCHOLARSHIP = "SCHOLARSHIP"
    LATE_FINE = "LATE_FINE"
    WAIVER = "WAIVER"
    CORRECTION = "CORRECTION"


class AssignmentStatus(str, Enum):
    ACTIVE = "ACTIVE"
    CANCELLED = "CANCELLED"


class PaymentStatus(str, Enum):
    CREATED = "CREATED"
    AUTHORIZED = "AUTHORIZED"
    CAPTURED = "CAPTURED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class InvoiceStatus(str, Enum):
    UNPAID = "UNPAID"
    PARTIAL = "PARTIAL"
    PAID = "PAID"
    OVERDUE = "OVERDUE"
    CANCELLED = "CANCELLED"


class PaymentAttemptStatus(str, Enum):
    CREATED = "CREATED"
    AUTHORIZED = "AUTHORIZED"
    CAPTURED = "CAPTURED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class WebhookProcessingStatus(str, Enum):
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class RefundStatus(str, Enum):
    CREATED = "CREATED"
    PENDING = "PENDING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class FeeCategory(Base):
    __tablename__ = "fee_categories"
    __table_args__ = (UniqueConstraint("name", name="uq_fee_categories_name"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FeeStructure(Base):
    __tablename__ = "fee_structures"
    __table_args__ = (
        UniqueConstraint(
            "academic_year_id", "class_id", "name", name="uq_fee_structures_year_class_name"
        ),
        CheckConstraint("total_amount > 0", name="ck_fee_structures_total_positive"),
        Index("ix_fee_structures_class_year", "class_id", "academic_year_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False
    )
    class_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    academic_year: Mapped["AcademicYear"] = relationship()
    school_class: Mapped["SchoolClass"] = relationship()
    items: Mapped[list["FeeStructureItem"]] = relationship(
        back_populates="fee_structure",
        cascade="all, delete-orphan",
        order_by="FeeStructureItem.fee_category_id",
    )
    installments: Mapped[list["FeeInstallment"]] = relationship(
        back_populates="fee_structure",
        cascade="all, delete-orphan",
        order_by="FeeInstallment.installment_number",
    )
    assignments: Mapped[list["StudentFeeAssignment"]] = relationship(back_populates="fee_structure")


class FeeStructureItem(Base):
    __tablename__ = "fee_structure_items"
    __table_args__ = (
        UniqueConstraint(
            "fee_structure_id", "fee_category_id", name="uq_fee_structure_item_category"
        ),
        CheckConstraint("amount > 0", name="ck_fee_structure_item_amount_positive"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    fee_structure_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fee_structures.id", ondelete="CASCADE"), nullable=False
    )
    fee_category_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fee_categories.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)

    fee_structure: Mapped[FeeStructure] = relationship(back_populates="items")
    fee_category: Mapped[FeeCategory] = relationship()


class FeeInstallment(Base):
    __tablename__ = "fee_installments"
    __table_args__ = (
        UniqueConstraint(
            "fee_structure_id", "installment_number", name="uq_fee_installment_number"
        ),
        CheckConstraint("installment_number > 0", name="ck_fee_installment_number_positive"),
        CheckConstraint("amount > 0", name="ck_fee_installment_amount_positive"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    fee_structure_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fee_structures.id", ondelete="CASCADE"), nullable=False
    )
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)

    fee_structure: Mapped[FeeStructure] = relationship(back_populates="installments")


class StudentFeeAssignment(Base):
    __tablename__ = "student_fee_assignments"
    __table_args__ = (
        CheckConstraint("total_amount > 0", name="ck_fee_assignment_total_positive"),
        CheckConstraint("discount_amount >= 0", name="ck_fee_assignment_discount_nonnegative"),
        CheckConstraint("net_amount >= 0", name="ck_fee_assignment_net_nonnegative"),
        CheckConstraint("status IN ('ACTIVE', 'CANCELLED')", name="ck_fee_assignment_status"),
        Index(
            "uq_fee_assignment_student_year_structure_active",
            "student_id",
            "academic_year_id",
            "fee_structure_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
            sqlite_where=text("status = 'ACTIVE'"),
        ),
        Index("ix_fee_assignment_year_status", "academic_year_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False
    )
    fee_structure_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fee_structures.id", ondelete="RESTRICT"), nullable=False
    )
    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_amount: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    net_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ACTIVE", server_default="ACTIVE"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    student: Mapped["Student"] = relationship()
    academic_year: Mapped["AcademicYear"] = relationship()
    fee_structure: Mapped[FeeStructure] = relationship(back_populates="assignments")
    adjustments: Mapped[list["FeeAdjustment"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan"
    )
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="assignment")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("invoice_number", name="uq_invoices_invoice_number"),
        UniqueConstraint(
            "fee_assignment_id", "installment_number", name="uq_invoice_assignment_installment"
        ),
        CheckConstraint("total_amount >= 0", name="ck_invoices_total_nonnegative"),
        CheckConstraint("installment_number > 0", name="ck_invoices_installment_number_positive"),
        Index("ix_invoices_student_due", "student_id", "due_date"),
        Index("ix_invoices_academic_year", "academic_year_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False)
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    fee_assignment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_fee_assignments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False
    )
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    installment_name: Mapped[str] = mapped_column(String(80), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    student: Mapped["Student"] = relationship()
    assignment: Mapped[StudentFeeAssignment] = relationship(back_populates="invoices")
    academic_year: Mapped["AcademicYear"] = relationship()
    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )
    adjustments: Mapped[list["FeeAdjustment"]] = relationship(back_populates="invoice")
    payment_allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="invoice")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_invoice_item_amount_positive"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    fee_category_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fee_categories.id", ondelete="RESTRICT"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)

    invoice: Mapped[Invoice] = relationship(back_populates="items")
    fee_category: Mapped[FeeCategory] = relationship()


class FeeAdjustment(Base):
    __tablename__ = "fee_adjustments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_fee_adjustment_amount_positive"),
        CheckConstraint(
            "adjustment_type IN ('DISCOUNT', 'SCHOLARSHIP', 'LATE_FINE', 'WAIVER', 'CORRECTION')",
            name="ck_fee_adjustment_type",
        ),
        Index("ix_fee_adjustments_assignment", "student_fee_assignment_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    student_fee_assignment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_fee_assignments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invoice_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=True
    )
    adjustment_type: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    approved_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    assignment: Mapped[StudentFeeAssignment] = relationship(back_populates="adjustments")
    invoice: Mapped[Invoice | None] = relationship(back_populates="adjustments")
    approver: Mapped["User"] = relationship()


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        CheckConstraint("currency = 'INR'", name="ck_payments_currency_inr"),
        CheckConstraint(
            "status IN ('CREATED', 'AUTHORIZED', 'CAPTURED', 'FAILED', 'CANCELLED')",
            name="ck_payments_status",
        ),
        UniqueConstraint("razorpay_payment_id", name="uq_payments_razorpay_payment_id"),
        UniqueConstraint("razorpay_order_id", name="uq_payments_razorpay_order_id"),
        UniqueConstraint("payer_user_id", "idempotency_key", name="uq_payments_payer_idempotency"),
        Index("ix_payments_student_status", "student_id", "status"),
        Index("ix_payments_payer_created", "payer_user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    payer_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="CREATED", server_default="CREATED"
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="payment")
    attempts: Mapped[list["PaymentAttempt"]] = relationship(back_populates="payment")
    refunds: Mapped[list["Refund"]] = relationship(back_populates="payment")
    receipt: Mapped["Receipt | None"] = relationship(back_populates="payment", uselist=False)


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (
        UniqueConstraint("payment_id", "invoice_id", name="uq_payment_allocation_invoice"),
        CheckConstraint("amount_allocated > 0", name="ck_payment_allocation_positive"),
        Index("ix_payment_allocations_invoice", "invoice_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False
    )
    amount_allocated: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="allocations")
    invoice: Mapped[Invoice] = relationship(back_populates="payment_allocations")


class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('CREATED', 'AUTHORIZED', 'CAPTURED', 'FAILED', 'CANCELLED')",
            name="ck_payment_attempts_status",
        ),
        UniqueConstraint("razorpay_payment_id", name="uq_payment_attempts_razorpay_payment_id"),
        Index("ix_payment_attempts_order_id", "razorpay_order_id"),
        Index("ix_payment_attempts_payment_status", "payment_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False
    )
    razorpay_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="CREATED", server_default="CREATED"
    )
    failure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="attempts")


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("provider_event_id", name="uq_webhook_events_provider_event_id"),
        CheckConstraint(
            "processing_status IN ('PROCESSING', 'PROCESSED', 'FAILED')",
            name="ck_webhook_events_processing_status",
        ),
        Index("ix_webhook_events_status_created", "processing_status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    provider_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=False
    )
    processing_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="PROCESSING", server_default="PROCESSING"
    )
    processing_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_refunds_amount_positive"),
        CheckConstraint(
            "status IN ('CREATED', 'PENDING', 'PROCESSED', 'FAILED')",
            name="ck_refunds_status",
        ),
        UniqueConstraint("razorpay_refund_id", name="uq_refunds_razorpay_refund_id"),
        UniqueConstraint("payment_id", "idempotency_key", name="uq_refunds_payment_idempotency"),
        Index("ix_refunds_payment_status", "payment_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False
    )
    razorpay_refund_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="CREATED", server_default="CREATED"
    )
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="refunds")
    allocations: Mapped[list["RefundAllocation"]] = relationship(back_populates="refund")


class RefundAllocation(Base):
    __tablename__ = "refund_allocations"
    __table_args__ = (
        UniqueConstraint("refund_id", "payment_allocation_id", name="uq_refund_allocation_item"),
        CheckConstraint("amount > 0", name="ck_refund_allocation_amount_positive"),
        Index("ix_refund_allocations_payment_allocation", "payment_allocation_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    refund_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("refunds.id", ondelete="RESTRICT"), nullable=False
    )
    payment_allocation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payment_allocations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)

    refund: Mapped[Refund] = relationship(back_populates="allocations")
    payment_allocation: Mapped[PaymentAllocation] = relationship()


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_receipts_receipt_number"),
        UniqueConstraint("payment_id", name="uq_receipts_payment_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    receipt_number: Mapped[str] = mapped_column(String(40), nullable=False)
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="receipt")
