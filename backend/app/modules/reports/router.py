from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db import get_db
from app.models.auth import User, UserRole
from app.schemas.reports import (
    ClassCollection,
    CollectionPeriod,
    FailedPaymentAttempt,
    FeeCollectionReport,
    InstallmentCollection,
    PendingFeePage,
    ReportDashboard,
    StudentLedgerReport,
)
from app.services import reporting

router = APIRouter(prefix="/reports", tags=["financial reports"])
report_reader = require_roles(UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT)


@router.get("/dashboard", response_model=ReportDashboard)
def dashboard(
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> ReportDashboard:
    return reporting.get_dashboard(db, academic_year_id, class_id)


@router.get("/fee-collection", response_model=FeeCollectionReport)
def fee_collection(
    academic_year_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> FeeCollectionReport:
    return reporting.get_fee_collection(db, academic_year_id, from_date, to_date)


@router.get("/fee-collection/export")
def export_fee_collection(
    academic_year_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> Response:
    content = reporting.export_fee_collection_csv(db, academic_year_id, from_date, to_date)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="fee-collection.csv"'},
    )


@router.get("/pending-fees", response_model=PendingFeePage)
def pending_fees(
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    overdue_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> PendingFeePage:
    return reporting.get_pending_fees(db, academic_year_id, class_id, overdue_only, limit, offset)


@router.get("/daily-collection", response_model=list[CollectionPeriod])
def daily_collection(
    from_date: date | None = None,
    to_date: date | None = None,
    academic_year_id: UUID | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> list[CollectionPeriod]:
    end_date = to_date or datetime.now(timezone.utc).date()
    start_date = from_date or end_date - timedelta(days=29)
    return reporting.get_daily_collection(db, start_date, end_date, academic_year_id)


@router.get("/monthly-collection", response_model=list[CollectionPeriod])
def monthly_collection(
    year: int = Query(
        default_factory=lambda: datetime.now(timezone.utc).year,
        ge=2000,
        le=2100,
    ),
    academic_year_id: UUID | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> list[CollectionPeriod]:
    return reporting.get_monthly_collection(db, year, academic_year_id)


@router.get("/class-wise-collection", response_model=list[ClassCollection])
def class_wise_collection(
    academic_year_id: UUID | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> list[ClassCollection]:
    return reporting.get_class_wise_collection(db, academic_year_id)


@router.get("/installment-wise-collection", response_model=list[InstallmentCollection])
def installment_wise_collection(
    academic_year_id: UUID | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> list[InstallmentCollection]:
    return reporting.get_installment_wise_collection(db, academic_year_id)


@router.get("/failed-payments", response_model=list[FailedPaymentAttempt])
def failed_payments(
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> list[FailedPaymentAttempt]:
    return reporting.list_failed_payment_attempts(
        db, academic_year_id, class_id, limit, offset
    )


@router.get("/student-ledger", response_model=StudentLedgerReport)
def student_ledger(
    student_id: UUID,
    academic_year_id: UUID | None = None,
    _actor: User = Depends(report_reader),
    db: Session = Depends(get_db),
) -> StudentLedgerReport:
    return reporting.get_student_ledger(db, student_id, academic_year_id)
