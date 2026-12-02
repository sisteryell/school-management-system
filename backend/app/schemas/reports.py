from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class CollectionPeriod(BaseModel):
    period: str
    collected_amount: int
    refund_amount: int
    net_amount: int


class ClassCollection(BaseModel):
    class_id: UUID | None
    class_name: str
    fee_demand: int
    collected_amount: int
    refund_amount: int
    net_amount: int
    outstanding_amount: int
    overdue_amount: int


class InstallmentCollection(BaseModel):
    installment_number: int
    fee_demand: int
    collected_amount: int
    refund_amount: int
    net_amount: int
    outstanding_amount: int


class PaymentMethodCollection(BaseModel):
    payment_method: str
    collected_amount: int
    refund_amount: int
    net_amount: int


class ReportDashboard(BaseModel):
    academic_year_id: UUID | None
    active_students: int
    fee_demand: int
    collected_amount: int
    refund_amount: int
    net_collection: int
    outstanding_amount: int
    overdue_amount: int
    today_collection: int
    month_collection: int
    failed_transactions: int
    class_wise_collection: list[ClassCollection]
    installment_wise_collection: list[InstallmentCollection]
    payment_methods: list[PaymentMethodCollection]
    daily_collection: list[CollectionPeriod]
    monthly_collection: list[CollectionPeriod]


class FeeCollectionReport(BaseModel):
    academic_year_id: UUID | None
    from_date: date | None
    to_date: date | None
    fee_demand: int
    outstanding_amount: int
    collected_amount: int
    refund_amount: int
    net_collection: int


class PendingFeeItem(BaseModel):
    invoice_id: UUID
    invoice_number: str
    student_id: UUID
    admission_number: str
    student_name: str
    class_id: UUID | None
    class_name: str
    academic_year_id: UUID
    academic_year: str
    installment_number: int
    due_date: date
    fee_demand: int
    paid_amount: int
    outstanding_amount: int
    status: str


class PendingFeePage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[PendingFeeItem]


class StudentLedger(BaseModel):
    invoice_id: UUID
    invoice_number: str
    academic_year_id: UUID
    academic_year: str
    class_name: str
    installment_number: int
    issue_date: date
    due_date: date
    fee_demand: int
    adjustments: int
    collected_amount: int
    refund_amount: int
    paid_amount: int
    outstanding_amount: int
    status: str


class StudentLedgerReport(BaseModel):
    student_id: UUID
    admission_number: str
    student_name: str
    entries: list[StudentLedger]


class FailedPaymentAttempt(BaseModel):
    attempt_id: UUID
    payment_id: UUID
    student_id: UUID
    admission_number: str
    student_name: str
    amount: int
    attempted_at: datetime
    failure_reason: str | None
