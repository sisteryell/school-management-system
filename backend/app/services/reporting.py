import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models.fees import (
    FeeAdjustment,
    Invoice,
    Payment,
    PaymentAllocation,
    PaymentAttempt,
    Refund,
    RefundAllocation,
)
from app.models.school import AcademicYear, Enrollment, SchoolClass, Student
from app.schemas.reports import (
    ClassCollection,
    CollectionPeriod,
    FailedPaymentAttempt,
    FeeCollectionReport,
    InstallmentCollection,
    PaymentMethodCollection,
    PendingFeeItem,
    PendingFeePage,
    ReportDashboard,
    StudentLedger,
    StudentLedgerReport,
)

CREDIT_ADJUSTMENTS = ("DISCOUNT", "SCHOLARSHIP", "WAIVER")
MAX_REPORT_DAYS = 366


def _utc_date(value: datetime) -> date:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).date()


def _ledger_rows(
    db: Session,
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    student_id: UUID | None = None,
) -> list[dict[str, Any]]:
    adjustment_delta = case(
        (FeeAdjustment.adjustment_type.in_(CREDIT_ADJUSTMENTS), -FeeAdjustment.amount),
        else_=FeeAdjustment.amount,
    )
    adjustments = (
        select(
            FeeAdjustment.invoice_id.label("invoice_id"),
            func.sum(adjustment_delta).label("adjustment_amount"),
        )
        .where(FeeAdjustment.invoice_id.is_not(None))
        .group_by(FeeAdjustment.invoice_id)
        .subquery()
    )
    collected = (
        select(
            PaymentAllocation.invoice_id.label("invoice_id"),
            func.sum(PaymentAllocation.amount_allocated).label("collected_amount"),
        )
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(Payment.status == "CAPTURED")
        .group_by(PaymentAllocation.invoice_id)
        .subquery()
    )
    refunds = (
        select(
            PaymentAllocation.invoice_id.label("invoice_id"),
            func.sum(RefundAllocation.amount).label("refund_amount"),
        )
        .join(RefundAllocation, RefundAllocation.payment_allocation_id == PaymentAllocation.id)
        .join(Refund, Refund.id == RefundAllocation.refund_id)
        .where(Refund.status == "PROCESSED")
        .group_by(PaymentAllocation.invoice_id)
        .subquery()
    )
    statement = (
        select(
            Invoice.id.label("invoice_id"),
            Invoice.invoice_number,
            Invoice.student_id,
            Student.admission_number,
            Student.first_name,
            Student.last_name,
            Invoice.academic_year_id,
            AcademicYear.name.label("academic_year"),
            Invoice.installment_number,
            Invoice.issue_date,
            Invoice.due_date,
            Invoice.total_amount,
            Invoice.cancelled_at,
            func.coalesce(adjustments.c.adjustment_amount, 0).label("adjustment_amount"),
            func.coalesce(collected.c.collected_amount, 0).label("collected_amount"),
            func.coalesce(refunds.c.refund_amount, 0).label("refund_amount"),
            Enrollment.class_id,
            SchoolClass.name.label("class_name"),
        )
        .join(Student, Student.id == Invoice.student_id)
        .join(AcademicYear, AcademicYear.id == Invoice.academic_year_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .outerjoin(SchoolClass, SchoolClass.id == Enrollment.class_id)
        .outerjoin(adjustments, adjustments.c.invoice_id == Invoice.id)
        .outerjoin(collected, collected.c.invoice_id == Invoice.id)
        .outerjoin(refunds, refunds.c.invoice_id == Invoice.id)
        .order_by(Invoice.due_date, Invoice.invoice_number)
    )
    if academic_year_id is not None:
        statement = statement.where(Invoice.academic_year_id == academic_year_id)
    if class_id is not None:
        statement = statement.where(Enrollment.class_id == class_id)
    if student_id is not None:
        statement = statement.where(Invoice.student_id == student_id)

    today = datetime.now(timezone.utc).date()
    rows: list[dict[str, Any]] = []
    for row in db.execute(statement).mappings():
        adjustment_amount = int(row["adjustment_amount"] or 0)
        fee_demand = max(0, int(row["total_amount"]) + adjustment_amount)
        collected_amount = int(row["collected_amount"] or 0)
        refund_amount = int(row["refund_amount"] or 0)
        paid_amount = max(0, collected_amount - refund_amount)
        is_cancelled = row["cancelled_at"] is not None
        outstanding_amount = 0 if is_cancelled else max(0, fee_demand - paid_amount)
        if is_cancelled:
            invoice_status = "CANCELLED"
        elif outstanding_amount == 0:
            invoice_status = "PAID"
        elif row["due_date"] < today:
            invoice_status = "OVERDUE"
        elif paid_amount:
            invoice_status = "PARTIAL"
        else:
            invoice_status = "UNPAID"
        rows.append(
            {
                **row,
                "adjustment_amount": adjustment_amount,
                "fee_demand": 0 if is_cancelled else fee_demand,
                "collected_amount": collected_amount,
                "refund_amount": refund_amount,
                "paid_amount": paid_amount,
                "outstanding_amount": outstanding_amount,
                "status": invoice_status,
                "overdue_amount": outstanding_amount if invoice_status == "OVERDUE" else 0,
                "class_name": row["class_name"] or "Unassigned",
            }
        )
    return rows


def _date_bounds(
    from_date: date | None, to_date: date | None
) -> tuple[datetime | None, datetime | None]:
    if from_date and to_date and from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="from_date must be on or before to_date",
        )
    if from_date and to_date and (to_date - from_date).days >= MAX_REPORT_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Date range cannot exceed {MAX_REPORT_DAYS} days",
        )
    start = datetime.combine(from_date, time.min, tzinfo=timezone.utc) if from_date else None
    end = (
        datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        if to_date
        else None
    )
    return start, end


def _safe_csv_text(value: str) -> str:
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def _in_period(column, start: datetime | None, end: datetime | None):
    conditions = [column.is_not(None)]
    if start is not None:
        conditions.append(column >= start)
    if end is not None:
        conditions.append(column < end)
    return conditions


def _collection_totals(
    db: Session,
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> tuple[int, int]:
    start, end = _date_bounds(from_date, to_date)
    payment_statement = (
        select(func.coalesce(func.sum(PaymentAllocation.amount_allocated), 0))
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .where(Payment.status == "CAPTURED")
        .where(*_in_period(Payment.paid_at, start, end))
    )
    refund_statement = (
        select(func.coalesce(func.sum(RefundAllocation.amount), 0))
        .join(Refund, Refund.id == RefundAllocation.refund_id)
        .join(
            PaymentAllocation,
            PaymentAllocation.id == RefundAllocation.payment_allocation_id,
        )
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .where(Refund.status == "PROCESSED")
        .where(*_in_period(Refund.updated_at, start, end))
    )
    if academic_year_id is not None:
        payment_statement = payment_statement.where(Invoice.academic_year_id == academic_year_id)
        refund_statement = refund_statement.where(Invoice.academic_year_id == academic_year_id)
    if class_id is not None:
        payment_statement = payment_statement.where(Enrollment.class_id == class_id)
        refund_statement = refund_statement.where(Enrollment.class_id == class_id)
    collected_amount = int(db.scalar(payment_statement) or 0)
    refund_amount = int(db.scalar(refund_statement) or 0)
    return collected_amount, refund_amount


def _periods(
    db: Session,
    start_date: date,
    count: int,
    step: str,
    academic_year_id: UUID | None,
    class_id: UUID | None = None,
) -> list[CollectionPeriod]:
    if step == "day":
        next_date = start_date + timedelta(days=count)
    else:
        month_index = start_date.month - 1 + count
        next_date = date(start_date.year + month_index // 12, month_index % 12 + 1, 1)
    start, end = _date_bounds(start_date, next_date - timedelta(days=1))
    gross_statement = (
        select(Payment.paid_at, PaymentAllocation.amount_allocated)
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .where(
            Payment.status == "CAPTURED",
            *_in_period(Payment.paid_at, start, end),
        )
    )
    refund_statement = (
        select(Refund.updated_at, RefundAllocation.amount)
        .join(RefundAllocation, RefundAllocation.refund_id == Refund.id)
        .join(
            PaymentAllocation,
            PaymentAllocation.id == RefundAllocation.payment_allocation_id,
        )
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .where(
            Refund.status == "PROCESSED",
            *_in_period(Refund.updated_at, start, end),
        )
    )
    if academic_year_id is not None:
        gross_statement = gross_statement.where(Invoice.academic_year_id == academic_year_id)
        refund_statement = refund_statement.where(Invoice.academic_year_id == academic_year_id)
    if class_id is not None:
        gross_statement = gross_statement.where(Enrollment.class_id == class_id)
        refund_statement = refund_statement.where(Enrollment.class_id == class_id)

    collected_by_period: dict[str, int] = {}
    refunded_by_period: dict[str, int] = {}
    for timestamp, amount in db.execute(gross_statement):
        if timestamp is not None:
            bucket_date = _utc_date(timestamp)
            key = bucket_date.isoformat() if step == "day" else bucket_date.strftime("%Y-%m")
            collected_by_period[key] = collected_by_period.get(key, 0) + int(amount)
    for timestamp, amount in db.execute(refund_statement):
        if timestamp is not None:
            bucket_date = _utc_date(timestamp)
            key = bucket_date.isoformat() if step == "day" else bucket_date.strftime("%Y-%m")
            refunded_by_period[key] = refunded_by_period.get(key, 0) + int(amount)

    if step == "day":
        periods = [start_date + timedelta(days=index) for index in range(count)]
    else:
        periods = []
        current = start_date
        for _ in range(count):
            periods.append(current)
            current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)

    result: list[CollectionPeriod] = []
    for period_start in periods:
        if step == "day":
            key = period_start.isoformat()
            label = key
        else:
            key = period_start.strftime("%Y-%m")
            label = key
        collected_amount = collected_by_period.get(key, 0)
        refund_amount = refunded_by_period.get(key, 0)
        result.append(
            CollectionPeriod(
                period=label,
                collected_amount=collected_amount,
                refund_amount=refund_amount,
                net_amount=collected_amount - refund_amount,
            )
        )
    return result


def _class_collections(rows: list[dict[str, Any]]) -> list[ClassCollection]:
    grouped: dict[UUID | None, dict[str, int | str]] = {}
    for row in rows:
        class_id = row["class_id"]
        metrics = grouped.setdefault(
            class_id,
            {
                "class_name": row["class_name"],
                "fee_demand": 0,
                "collected_amount": 0,
                "refund_amount": 0,
                "outstanding_amount": 0,
                "overdue_amount": 0,
            },
        )
        for metric in (
            "fee_demand",
            "collected_amount",
            "refund_amount",
            "outstanding_amount",
            "overdue_amount",
        ):
            metrics[metric] = int(metrics[metric]) + int(row[metric])
    return [
        ClassCollection(
            class_id=class_id,
            class_name=str(metrics["class_name"]),
            fee_demand=int(metrics["fee_demand"]),
            collected_amount=int(metrics["collected_amount"]),
            refund_amount=int(metrics["refund_amount"]),
            net_amount=int(metrics["collected_amount"]) - int(metrics["refund_amount"]),
            outstanding_amount=int(metrics["outstanding_amount"]),
            overdue_amount=int(metrics["overdue_amount"]),
        )
        for class_id, metrics in sorted(
            grouped.items(), key=lambda item: str(item[1]["class_name"]).casefold()
        )
    ]


def _installment_collections(rows: list[dict[str, Any]]) -> list[InstallmentCollection]:
    grouped: dict[int, dict[str, int]] = {}
    for row in rows:
        number = int(row["installment_number"])
        metrics = grouped.setdefault(
            number,
            {
                "fee_demand": 0,
                "collected_amount": 0,
                "refund_amount": 0,
                "outstanding_amount": 0,
            },
        )
        for metric in metrics:
            metrics[metric] += int(row[metric])
    return [
        InstallmentCollection(
            installment_number=number,
            fee_demand=metrics["fee_demand"],
            collected_amount=metrics["collected_amount"],
            refund_amount=metrics["refund_amount"],
            net_amount=metrics["collected_amount"] - metrics["refund_amount"],
            outstanding_amount=metrics["outstanding_amount"],
        )
        for number, metrics in sorted(grouped.items())
    ]


def _payment_methods(
    db: Session, academic_year_id: UUID | None, class_id: UUID | None
) -> list[PaymentMethodCollection]:
    payment_statement = (
        select(Payment.payment_method, func.sum(PaymentAllocation.amount_allocated))
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .where(Payment.status == "CAPTURED")
        .group_by(Payment.payment_method)
    )
    refund_statement = (
        select(Payment.payment_method, func.sum(RefundAllocation.amount))
        .join(Refund, Refund.id == RefundAllocation.refund_id)
        .join(Payment, Payment.id == Refund.payment_id)
        .join(PaymentAllocation, PaymentAllocation.id == RefundAllocation.payment_allocation_id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.student_id == Invoice.student_id,
                Enrollment.academic_year_id == Invoice.academic_year_id,
            ),
        )
        .where(Refund.status == "PROCESSED")
        .group_by(Payment.payment_method)
    )
    if academic_year_id is not None:
        payment_statement = payment_statement.where(Invoice.academic_year_id == academic_year_id)
        refund_statement = refund_statement.where(Invoice.academic_year_id == academic_year_id)
    if class_id is not None:
        payment_statement = payment_statement.where(Enrollment.class_id == class_id)
        refund_statement = refund_statement.where(Enrollment.class_id == class_id)
    gross = {method: int(amount or 0) for method, amount in db.execute(payment_statement)}
    refunded = {method: int(amount or 0) for method, amount in db.execute(refund_statement)}
    return [
        PaymentMethodCollection(
            payment_method=method,
            collected_amount=gross.get(method, 0),
            refund_amount=refunded.get(method, 0),
            net_amount=gross.get(method, 0) - refunded.get(method, 0),
        )
        for method in sorted(gross.keys() | refunded.keys())
    ]


def _failed_attempt_count(
    db: Session, academic_year_id: UUID | None, class_id: UUID | None
) -> int:
    statement = (
        select(func.count(func.distinct(PaymentAttempt.id)))
        .join(Payment, Payment.id == PaymentAttempt.payment_id)
        .where(PaymentAttempt.status == "FAILED")
    )
    if academic_year_id is not None or class_id is not None:
        invoice_scope = select(PaymentAllocation.payment_id).join(
            Invoice, Invoice.id == PaymentAllocation.invoice_id
        )
        if academic_year_id is not None:
            invoice_scope = invoice_scope.where(Invoice.academic_year_id == academic_year_id)
        if class_id is not None:
            invoice_scope = invoice_scope.join(
                Enrollment,
                and_(
                    Enrollment.student_id == Invoice.student_id,
                    Enrollment.academic_year_id == Invoice.academic_year_id,
                ),
            ).where(Enrollment.class_id == class_id)
        statement = statement.where(Payment.id.in_(invoice_scope))
    return int(db.scalar(statement) or 0)


def get_dashboard(
    db: Session, academic_year_id: UUID | None = None, class_id: UUID | None = None
) -> ReportDashboard:
    year_id = academic_year_id
    if year_id is None:
        year_id = db.scalar(select(AcademicYear.id).where(AcademicYear.is_current.is_(True)))
    rows = _ledger_rows(db, year_id, class_id)
    fee_demand = sum(row["fee_demand"] for row in rows)
    outstanding_amount = sum(row["outstanding_amount"] for row in rows)
    overdue_amount = sum(row["overdue_amount"] for row in rows)
    collected_amount = sum(row["collected_amount"] for row in rows)
    refund_amount = sum(row["refund_amount"] for row in rows)
    today = datetime.now(timezone.utc).date()
    first_of_month = today.replace(day=1)
    today_gross, today_refunds = _collection_totals(
        db, year_id, class_id, from_date=today, to_date=today
    )
    month_gross, month_refunds = _collection_totals(
        db, year_id, class_id, from_date=first_of_month, to_date=today
    )
    if year_id is None:
        active_students_query = select(func.count(Student.id)).where(Student.status == "ACTIVE")
    else:
        active_students_query = (
            select(func.count(func.distinct(Student.id)))
            .join(Enrollment, Enrollment.student_id == Student.id)
            .where(
                Student.status == "ACTIVE",
                Enrollment.status == "ACTIVE",
                Enrollment.academic_year_id == year_id,
            )
        )
    if class_id is not None and year_id is not None:
        active_students_query = active_students_query.where(Enrollment.class_id == class_id)
    active_students = int(db.scalar(active_students_query) or 0)
    return ReportDashboard(
        academic_year_id=year_id,
        active_students=active_students,
        fee_demand=fee_demand,
        collected_amount=collected_amount,
        refund_amount=refund_amount,
        net_collection=collected_amount - refund_amount,
        outstanding_amount=outstanding_amount,
        overdue_amount=overdue_amount,
        today_collection=today_gross - today_refunds,
        month_collection=month_gross - month_refunds,
        failed_transactions=_failed_attempt_count(db, year_id, class_id),
        class_wise_collection=_class_collections(rows),
        installment_wise_collection=_installment_collections(rows),
        payment_methods=_payment_methods(db, year_id, class_id),
        daily_collection=_periods(db, today - timedelta(days=29), 30, "day", year_id, class_id),
        monthly_collection=_periods(db, date(today.year, 1, 1), 12, "month", year_id, class_id),
    )


def get_fee_collection(
    db: Session,
    academic_year_id: UUID | None,
    from_date: date | None,
    to_date: date | None,
) -> FeeCollectionReport:
    rows = _ledger_rows(db, academic_year_id)
    collected_amount, refund_amount = _collection_totals(
        db, academic_year_id, from_date=from_date, to_date=to_date
    )
    return FeeCollectionReport(
        academic_year_id=academic_year_id,
        from_date=from_date,
        to_date=to_date,
        fee_demand=sum(row["fee_demand"] for row in rows),
        outstanding_amount=sum(row["outstanding_amount"] for row in rows),
        collected_amount=collected_amount,
        refund_amount=refund_amount,
        net_collection=collected_amount - refund_amount,
    )


def get_pending_fees(
    db: Session,
    academic_year_id: UUID | None,
    class_id: UUID | None,
    overdue_only: bool,
    limit: int,
    offset: int,
) -> PendingFeePage:
    items = [
        PendingFeeItem(
            invoice_id=row["invoice_id"],
            invoice_number=row["invoice_number"],
            student_id=row["student_id"],
            admission_number=row["admission_number"],
            student_name=f'{row["first_name"]} {row["last_name"]}',
            class_id=row["class_id"],
            class_name=row["class_name"],
            academic_year_id=row["academic_year_id"],
            academic_year=row["academic_year"],
            installment_number=row["installment_number"],
            due_date=row["due_date"],
            fee_demand=row["fee_demand"],
            paid_amount=row["paid_amount"],
            outstanding_amount=row["outstanding_amount"],
            status=row["status"],
        )
        for row in _ledger_rows(db, academic_year_id, class_id)
        if row["outstanding_amount"] > 0 and (not overdue_only or row["status"] == "OVERDUE")
    ]
    return PendingFeePage(
        total=len(items),
        limit=limit,
        offset=offset,
        items=items[offset : offset + limit],
    )


def get_daily_collection(
    db: Session,
    from_date: date,
    to_date: date,
    academic_year_id: UUID | None,
) -> list[CollectionPeriod]:
    _date_bounds(from_date, to_date)
    return _periods(
        db,
        from_date,
        (to_date - from_date).days + 1,
        "day",
        academic_year_id,
    )


def get_monthly_collection(
    db: Session, year: int, academic_year_id: UUID | None
) -> list[CollectionPeriod]:
    return _periods(db, date(year, 1, 1), 12, "month", academic_year_id)


def get_class_wise_collection(
    db: Session, academic_year_id: UUID | None
) -> list[ClassCollection]:
    return _class_collections(_ledger_rows(db, academic_year_id))


def get_installment_wise_collection(
    db: Session, academic_year_id: UUID | None
) -> list[InstallmentCollection]:
    return _installment_collections(_ledger_rows(db, academic_year_id))


def get_student_ledger(
    db: Session, student_id: UUID, academic_year_id: UUID | None
) -> StudentLedgerReport:
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    rows = _ledger_rows(db, academic_year_id, student_id=student_id)
    return StudentLedgerReport(
        student_id=student.id,
        admission_number=student.admission_number,
        student_name=f"{student.first_name} {student.last_name}",
        entries=[
            StudentLedger(
                invoice_id=row["invoice_id"],
                invoice_number=row["invoice_number"],
                academic_year_id=row["academic_year_id"],
                academic_year=row["academic_year"],
                class_name=row["class_name"],
                installment_number=row["installment_number"],
                issue_date=row["issue_date"],
                due_date=row["due_date"],
                fee_demand=row["fee_demand"],
                adjustments=row["adjustment_amount"],
                collected_amount=row["collected_amount"],
                refund_amount=row["refund_amount"],
                paid_amount=row["paid_amount"],
                outstanding_amount=row["outstanding_amount"],
                status=row["status"],
            )
            for row in rows
        ],
    )


def list_failed_payment_attempts(
    db: Session,
    academic_year_id: UUID | None,
    class_id: UUID | None,
    limit: int,
    offset: int,
) -> list[FailedPaymentAttempt]:
    statement = (
        select(PaymentAttempt, Payment, Student)
        .join(Payment, Payment.id == PaymentAttempt.payment_id)
        .join(Student, Student.id == Payment.student_id)
        .where(PaymentAttempt.status == "FAILED")
        .order_by(PaymentAttempt.created_at.desc(), PaymentAttempt.id)
        .offset(offset)
        .limit(limit)
    )
    if academic_year_id is not None or class_id is not None:
        invoice_scope = select(PaymentAllocation.payment_id).join(
            Invoice, Invoice.id == PaymentAllocation.invoice_id
        )
        if academic_year_id is not None:
            invoice_scope = invoice_scope.where(Invoice.academic_year_id == academic_year_id)
        if class_id is not None:
            invoice_scope = invoice_scope.join(
                Enrollment,
                and_(
                    Enrollment.student_id == Invoice.student_id,
                    Enrollment.academic_year_id == Invoice.academic_year_id,
                ),
            ).where(Enrollment.class_id == class_id)
        statement = statement.where(Payment.id.in_(invoice_scope))
    return [
        FailedPaymentAttempt(
            attempt_id=attempt.id,
            payment_id=payment.id,
            student_id=student.id,
            admission_number=student.admission_number,
            student_name=f"{student.first_name} {student.last_name}",
            amount=payment.amount,
            attempted_at=attempt.created_at,
            failure_reason=attempt.failure_reason,
        )
        for attempt, payment, student in db.execute(statement)
    ]


def export_fee_collection_csv(
    db: Session,
    academic_year_id: UUID | None,
    from_date: date | None,
    to_date: date | None,
) -> str:
    start, end = _date_bounds(from_date, to_date)
    payments_query = (
        select(
            Payment.id,
            Payment.paid_at,
            Student.admission_number,
            Student.first_name,
            Student.last_name,
            Payment.payment_method,
            func.sum(PaymentAllocation.amount_allocated).label("amount"),
        )
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .join(Student, Student.id == Payment.student_id)
        .where(Payment.status == "CAPTURED")
        .where(*_in_period(Payment.paid_at, start, end))
        .group_by(
            Payment.id,
            Payment.paid_at,
            Student.admission_number,
            Student.first_name,
            Student.last_name,
            Payment.payment_method,
        )
        .order_by(Payment.paid_at, Payment.id)
    )
    refunds_query = (
        select(
            Refund.id,
            Refund.updated_at,
            Student.admission_number,
            Student.first_name,
            Student.last_name,
            Payment.payment_method,
            func.sum(RefundAllocation.amount).label("amount"),
        )
        .join(RefundAllocation, RefundAllocation.refund_id == Refund.id)
        .join(
            PaymentAllocation,
            PaymentAllocation.id == RefundAllocation.payment_allocation_id,
        )
        .join(Payment, Payment.id == Refund.payment_id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .join(Student, Student.id == Payment.student_id)
        .where(Refund.status == "PROCESSED")
        .where(*_in_period(Refund.updated_at, start, end))
        .group_by(
            Refund.id,
            Refund.updated_at,
            Student.admission_number,
            Student.first_name,
            Student.last_name,
            Payment.payment_method,
        )
        .order_by(Refund.updated_at, Refund.id)
    )
    if academic_year_id is not None:
        payments_query = payments_query.where(Invoice.academic_year_id == academic_year_id)
        refunds_query = refunds_query.where(Invoice.academic_year_id == academic_year_id)

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "transaction_type",
            "transaction_id",
            "transaction_date_utc",
            "admission_number",
            "student_name",
            "payment_method",
            "amount_paise",
        ]
    )
    for row in db.execute(payments_query).mappings():
        writer.writerow(
            [
                "CAPTURED_PAYMENT",
                row["id"],
                row["paid_at"].replace(tzinfo=row["paid_at"].tzinfo or timezone.utc)
                .astimezone(timezone.utc)
                .isoformat(),
                _safe_csv_text(row["admission_number"]),
                _safe_csv_text(f'{row["first_name"]} {row["last_name"]}'),
                row["payment_method"],
                int(row["amount"]),
            ]
        )
    for row in db.execute(refunds_query).mappings():
        writer.writerow(
            [
                "PROCESSED_REFUND",
                row["id"],
                row["updated_at"].replace(tzinfo=row["updated_at"].tzinfo or timezone.utc)
                .astimezone(timezone.utc)
                .isoformat(),
                _safe_csv_text(row["admission_number"]),
                _safe_csv_text(f'{row["first_name"]} {row["last_name"]}'),
                row["payment_method"],
                -int(row["amount"]),
            ]
        )
    return output.getvalue()
