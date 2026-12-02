from collections import defaultdict
from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.auth import User
from app.models.fees import (
    FeeAdjustment,
    FeeAdjustmentType,
    FeeCategory,
    FeeInstallment,
    FeeStructure,
    FeeStructureItem,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
    Refund,
    RefundAllocation,
    StudentFeeAssignment,
)
from app.models.school import (
    AcademicYear,
    Enrollment,
    EnrollmentStatus,
    Parent,
    SchoolClass,
    Student,
    StudentGuardian,
)
from app.schemas.fees import (
    FeeAdjustmentCreate,
    FeeAdjustmentResponse,
    FeeAssignmentCreate,
    FeeAssignmentResponse,
    FeeCategoryCreate,
    FeeCategoryResponse,
    FeeCategoryUpdate,
    FeeDueResponse,
    FeeDueStudent,
    FeeStructureActivation,
    FeeStructureResponse,
    FeeStructureUpsert,
    InvoiceCancel,
    InvoiceItemResponse,
    InvoiceResponse,
)
from app.services.school_audit import record_school_audit

CREDIT_ADJUSTMENTS = (
    FeeAdjustmentType.DISCOUNT.value,
    FeeAdjustmentType.SCHOLARSHIP.value,
    FeeAdjustmentType.WAIVER.value,
)
ASSIGNMENT_ADJUSTMENTS = (*CREDIT_ADJUSTMENTS, FeeAdjustmentType.CORRECTION.value)


def _not_found(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _structure_query():
    return select(FeeStructure).options(
        selectinload(FeeStructure.items).selectinload(FeeStructureItem.fee_category),
        selectinload(FeeStructure.installments),
    )


def list_categories(db: Session, include_inactive: bool = False) -> list[FeeCategoryResponse]:
    statement = select(FeeCategory).order_by(FeeCategory.name)
    if not include_inactive:
        statement = statement.where(FeeCategory.is_active.is_(True))
    return [FeeCategoryResponse.model_validate(row) for row in db.scalars(statement).all()]


def create_category(db: Session, actor: User, payload: FeeCategoryCreate) -> FeeCategoryResponse:
    category = FeeCategory(**payload.model_dump())
    try:
        db.add(category)
        db.flush()
        record_school_audit(db, actor.id, "fee_category", category.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("A fee category with this name already exists") from None
    db.refresh(category)
    return FeeCategoryResponse.model_validate(category)


def update_category(
    db: Session, actor: User, category_id: UUID, payload: FeeCategoryUpdate
) -> FeeCategoryResponse:
    category = db.scalar(select(FeeCategory).where(FeeCategory.id == category_id).with_for_update())
    if category is None:
        raise _not_found("Fee category not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(
        changes.get(field) is None for field in ("name", "is_active") if field in changes
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one valid field to update",
        )
    is_referenced = db.scalar(
        select(FeeStructureItem.id).where(FeeStructureItem.fee_category_id == category.id).limit(1)
    ) or db.scalar(
        select(InvoiceItem.id).where(InvoiceItem.fee_category_id == category.id).limit(1)
    )
    if is_referenced and any(key in changes for key in ("name", "description")):
        raise _conflict("Used fee categories cannot be renamed or edited")
    for field, value in changes.items():
        setattr(category, field, value)
    try:
        record_school_audit(
            db, actor.id, "fee_category", category.id, "updated", {"changed_fields": len(changes)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("A fee category with this name already exists") from None
    db.refresh(category)
    return FeeCategoryResponse.model_validate(category)


def _validate_structure_payload(
    db: Session, payload: FeeStructureUpsert
) -> tuple[AcademicYear, int]:
    year = db.get(AcademicYear, payload.academic_year_id)
    if year is None:
        raise _not_found("Academic year not found")
    school_class = db.scalar(
        select(SchoolClass.id).where(
            SchoolClass.id == payload.class_id, SchoolClass.is_active.is_(True)
        )
    )
    if school_class is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Fee structure must belong to an active class",
        )
    categories = db.scalars(
        select(FeeCategory).where(
            FeeCategory.id.in_([item.fee_category_id for item in payload.items]),
            FeeCategory.is_active.is_(True),
        )
    ).all()
    if len(categories) != len(payload.items):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="All fee categories must exist and be active",
        )
    if any(
        not year.start_date <= installment.due_date <= year.end_date
        for installment in payload.installments
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Installment due dates must fall within the academic year",
        )
    return year, sum(item.amount for item in payload.items)


def _set_structure_components(
    structure: FeeStructure, payload: FeeStructureUpsert, total_amount: int
) -> None:
    structure.academic_year_id = payload.academic_year_id
    structure.class_id = payload.class_id
    structure.name = payload.name
    structure.total_amount = total_amount
    structure.items = [
        FeeStructureItem(
            fee_category_id=item.fee_category_id,
            amount=item.amount,
            description=item.description,
        )
        for item in payload.items
    ]
    structure.installments = [
        FeeInstallment(**installment.model_dump())
        for installment in sorted(payload.installments, key=lambda row: row.installment_number)
    ]


def list_structures(
    db: Session, academic_year_id: UUID | None, class_id: UUID | None, include_inactive: bool
) -> list[FeeStructureResponse]:
    statement = _structure_query().order_by(
        FeeStructure.academic_year_id, FeeStructure.class_id, FeeStructure.name
    )
    if academic_year_id is not None:
        statement = statement.where(FeeStructure.academic_year_id == academic_year_id)
    if class_id is not None:
        statement = statement.where(FeeStructure.class_id == class_id)
    if not include_inactive:
        statement = statement.where(FeeStructure.is_active.is_(True))
    return [FeeStructureResponse.model_validate(row) for row in db.scalars(statement).all()]


def create_structure(db: Session, actor: User, payload: FeeStructureUpsert) -> FeeStructureResponse:
    _, total = _validate_structure_payload(db, payload)
    structure = FeeStructure(total_amount=total)
    _set_structure_components(structure, payload, total)
    try:
        db.add(structure)
        db.flush()
        record_school_audit(db, actor.id, "fee_structure", structure.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "A fee structure with this name already exists for the class and year"
        ) from None
    row = db.scalar(_structure_query().where(FeeStructure.id == structure.id))
    return FeeStructureResponse.model_validate(row)


def update_structure(
    db: Session, actor: User, structure_id: UUID, payload: FeeStructureUpsert
) -> FeeStructureResponse:
    structure = db.scalar(
        select(FeeStructure).where(FeeStructure.id == structure_id).with_for_update()
    )
    if structure is None:
        raise _not_found("Fee structure not found")
    if db.scalar(
        select(StudentFeeAssignment.id)
        .where(StudentFeeAssignment.fee_structure_id == structure.id)
        .limit(1)
    ):
        raise _conflict("Fee structures cannot be changed after they have been assigned")
    _, total = _validate_structure_payload(db, payload)
    _set_structure_components(structure, payload, total)
    try:
        record_school_audit(
            db,
            actor.id,
            "fee_structure",
            structure.id,
            "updated",
            {"changed_fields": 4},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "A fee structure with this name already exists for the class and year"
        ) from None
    row = db.scalar(_structure_query().where(FeeStructure.id == structure.id))
    return FeeStructureResponse.model_validate(row)


def set_structure_active(
    db: Session, actor: User, structure_id: UUID, payload: FeeStructureActivation
) -> FeeStructureResponse:
    structure = db.scalar(
        _structure_query().where(FeeStructure.id == structure_id).with_for_update()
    )
    if structure is None:
        raise _not_found("Fee structure not found")
    structure.is_active = payload.is_active
    record_school_audit(
        db,
        actor.id,
        "fee_structure",
        structure.id,
        "activation_changed",
        {"is_active": payload.is_active},
    )
    db.commit()
    return FeeStructureResponse.model_validate(
        db.scalar(_structure_query().where(FeeStructure.id == structure.id))
    )


def _assignment_query():
    return select(StudentFeeAssignment).options(selectinload(StudentFeeAssignment.adjustments))


def create_assignment(
    db: Session, actor: User, payload: FeeAssignmentCreate
) -> FeeAssignmentResponse:
    student = db.scalar(select(Student).where(Student.id == payload.student_id).with_for_update())
    if student is None:
        raise _not_found("Student not found")
    if student.status != "ACTIVE":
        raise _conflict("Only active students can receive fee assignments")
    structure = db.scalar(
        select(FeeStructure).where(FeeStructure.id == payload.fee_structure_id).with_for_update()
    )
    if structure is None or not structure.is_active:
        raise _not_found("Active fee structure not found")
    enrollment = db.scalar(
        select(Enrollment).where(
            Enrollment.student_id == student.id,
            Enrollment.academic_year_id == structure.academic_year_id,
            Enrollment.class_id == structure.class_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
    )
    if enrollment is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student must have an active enrollment in the fee structure's class and year",
        )
    assignment = StudentFeeAssignment(
        student_id=student.id,
        academic_year_id=structure.academic_year_id,
        fee_structure_id=structure.id,
        total_amount=structure.total_amount,
        discount_amount=0,
        net_amount=structure.total_amount,
    )
    try:
        db.add(assignment)
        db.flush()
        record_school_audit(db, actor.id, "fee_assignment", assignment.id, "created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "An active assignment for this student, academic year, and fee structure already exists"
        ) from None
    row = db.scalar(_assignment_query().where(StudentFeeAssignment.id == assignment.id))
    return FeeAssignmentResponse.model_validate(row)


def list_assignments(
    db: Session,
    student_id: UUID | None,
    academic_year_id: UUID | None,
    limit: int,
    offset: int,
) -> list[FeeAssignmentResponse]:
    statement = _assignment_query().order_by(
        StudentFeeAssignment.created_at.desc(), StudentFeeAssignment.id
    )
    if student_id is not None:
        statement = statement.where(StudentFeeAssignment.student_id == student_id)
    if academic_year_id is not None:
        statement = statement.where(StudentFeeAssignment.academic_year_id == academic_year_id)
    return [
        FeeAssignmentResponse.model_validate(row)
        for row in db.scalars(statement.offset(offset).limit(limit)).all()
    ]


def get_assignment(db: Session, assignment_id: UUID) -> FeeAssignmentResponse:
    row = db.scalar(_assignment_query().where(StudentFeeAssignment.id == assignment_id))
    if row is None:
        raise _not_found("Fee assignment not found")
    return FeeAssignmentResponse.model_validate(row)


def create_assignment_adjustment(
    db: Session, actor: User, assignment_id: UUID, payload: FeeAdjustmentCreate
) -> FeeAssignmentResponse:
    assignment = db.scalar(
        select(StudentFeeAssignment)
        .where(StudentFeeAssignment.id == assignment_id)
        .with_for_update()
    )
    if assignment is None:
        raise _not_found("Fee assignment not found")
    if assignment.status != "ACTIVE":
        raise _conflict("Cancelled fee assignments cannot be adjusted")
    if payload.adjustment_type.value not in ASSIGNMENT_ADJUSTMENTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Late fines must be recorded against an invoice",
        )
    if db.scalar(select(Invoice.id).where(Invoice.fee_assignment_id == assignment.id).limit(1)):
        raise _conflict("Assignment adjustments must be recorded before invoice generation")

    adjustment = FeeAdjustment(
        student_fee_assignment_id=assignment.id,
        adjustment_type=payload.adjustment_type.value,
        amount=payload.amount,
        reason=payload.reason,
        approved_by=actor.id,
    )
    db.add(adjustment)
    db.flush()
    credits = db.scalar(
        select(func.coalesce(func.sum(FeeAdjustment.amount), 0)).where(
            FeeAdjustment.student_fee_assignment_id == assignment.id,
            FeeAdjustment.invoice_id.is_(None),
            FeeAdjustment.adjustment_type.in_(CREDIT_ADJUSTMENTS),
        )
    )
    corrections = db.scalar(
        select(func.coalesce(func.sum(FeeAdjustment.amount), 0)).where(
            FeeAdjustment.student_fee_assignment_id == assignment.id,
            FeeAdjustment.invoice_id.is_(None),
            FeeAdjustment.adjustment_type == FeeAdjustmentType.CORRECTION.value,
        )
    )
    net_amount = assignment.total_amount - int(credits or 0) + int(corrections or 0)
    if int(credits or 0) > assignment.total_amount or net_amount < 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Discounts and scholarships cannot exceed the fee assignment total",
        )
    assignment.discount_amount = int(credits or 0)
    assignment.net_amount = net_amount
    record_school_audit(
        db,
        actor.id,
        "fee_adjustment",
        adjustment.id,
        "created",
        {"assignment_id": str(assignment.id), "type": payload.adjustment_type.value},
    )
    db.commit()
    return get_assignment(db, assignment.id)


def _allocate(total: int, weights: list[int]) -> list[int]:
    if total == 0:
        return [0 for _ in weights]
    denominator = sum(weights)
    allocated = [(total * weight) // denominator for weight in weights]
    remainder = total - sum(allocated)
    order = sorted(
        range(len(weights)),
        key=lambda index: (-(total * weights[index] % denominator), index),
    )
    for index in order[:remainder]:
        allocated[index] += 1
    return allocated


def generate_invoices(db: Session, actor: User, assignment_id: UUID) -> list[InvoiceResponse]:
    assignment = db.scalar(
        select(StudentFeeAssignment)
        .where(StudentFeeAssignment.id == assignment_id)
        .with_for_update()
    )
    if assignment is None:
        raise _not_found("Fee assignment not found")
    if assignment.status != "ACTIVE":
        raise _conflict("Cancelled fee assignments cannot generate invoices")
    structure = db.scalar(_structure_query().where(FeeStructure.id == assignment.fee_structure_id))
    if structure is None:
        raise _not_found("Fee structure not found")
    existing = db.scalars(
        select(Invoice)
        .where(Invoice.fee_assignment_id == assignment.id)
        .order_by(Invoice.installment_number)
    ).all()
    if existing:
        if len(existing) != len(structure.installments) or [
            row.installment_number for row in existing
        ] != list(range(1, len(structure.installments) + 1)):
            raise _conflict("Invoice generation is incomplete; contact an administrator")
        responses = get_invoices(db, invoice_ids=[row.id for row in existing])
        return sorted(responses, key=lambda row: row.installment_number)

    installment_amounts = _allocate(
        assignment.net_amount,
        [installment.amount for installment in structure.installments],
    )
    issued_on = date.today()
    created: list[Invoice] = []
    try:
        for installment, invoice_amount in zip(
            structure.installments, installment_amounts, strict=True
        ):
            invoice = Invoice(
                invoice_number=f"INV-{issued_on:%Y%m}-{uuid4().hex[:12].upper()}",
                student_id=assignment.student_id,
                fee_assignment_id=assignment.id,
                academic_year_id=assignment.academic_year_id,
                installment_number=installment.installment_number,
                installment_name=installment.name,
                issue_date=issued_on,
                due_date=installment.due_date,
                total_amount=invoice_amount,
            )
            if invoice_amount:
                category_amounts = _allocate(
                    invoice_amount, [item.amount for item in structure.items]
                )
                invoice.items = [
                    InvoiceItem(
                        fee_category_id=item.fee_category_id,
                        description=item.description or item.fee_category.name,
                        amount=amount,
                    )
                    for item, amount in zip(structure.items, category_amounts, strict=True)
                    if amount > 0
                ]
            db.add(invoice)
            created.append(invoice)
        db.flush()
        record_school_audit(
            db,
            actor.id,
            "fee_assignment",
            assignment.id,
            "invoices_generated",
            {"invoice_count": len(created)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Invoices already exist or could not be generated") from None
    responses = get_invoices(db, invoice_ids=[row.id for row in created])
    return sorted(responses, key=lambda row: row.installment_number)


def _invoice_balances(db: Session, invoices: list[Invoice]) -> dict[UUID, tuple[int, int]]:
    if not invoices:
        return {}
    invoice_ids = [invoice.id for invoice in invoices]
    adjustment_delta = case(
        (FeeAdjustment.adjustment_type.in_(CREDIT_ADJUSTMENTS), -FeeAdjustment.amount),
        else_=FeeAdjustment.amount,
    )
    adjustments = dict(
        db.execute(
            select(FeeAdjustment.invoice_id, func.sum(adjustment_delta))
            .where(FeeAdjustment.invoice_id.in_(invoice_ids))
            .group_by(FeeAdjustment.invoice_id)
        ).all()
    )
    payments = dict(
        db.execute(
            select(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount_allocated))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.invoice_id.in_(invoice_ids),
                Payment.status == "CAPTURED",
            )
            .group_by(PaymentAllocation.invoice_id)
        ).all()
    )
    refunds = dict(
        db.execute(
            select(PaymentAllocation.invoice_id, func.sum(RefundAllocation.amount))
            .join(RefundAllocation, RefundAllocation.payment_allocation_id == PaymentAllocation.id)
            .join(Refund, Refund.id == RefundAllocation.refund_id)
            .where(
                PaymentAllocation.invoice_id.in_(invoice_ids),
                Refund.status == "PROCESSED",
            )
            .group_by(PaymentAllocation.invoice_id)
        ).all()
    )
    balances: dict[UUID, tuple[int, int]] = {}
    for invoice in invoices:
        due = max(0, invoice.total_amount + int(adjustments.get(invoice.id, 0) or 0))
        paid = max(
            0,
            int(payments.get(invoice.id, 0) or 0) - int(refunds.get(invoice.id, 0) or 0),
        )
        balances[invoice.id] = (paid, max(0, due - paid))
    return balances


def _invoice_status(invoice: Invoice, paid: int, outstanding: int) -> InvoiceStatus:
    if invoice.cancelled_at is not None:
        return InvoiceStatus.CANCELLED
    if outstanding == 0:
        return InvoiceStatus.PAID
    if paid:
        return InvoiceStatus.PARTIAL
    if invoice.due_date < date.today():
        return InvoiceStatus.OVERDUE
    return InvoiceStatus.UNPAID


def _invoice_query():
    return select(Invoice).options(
        selectinload(Invoice.items).selectinload(InvoiceItem.fee_category),
        selectinload(Invoice.adjustments),
    )


def get_invoices(
    db: Session,
    invoice_ids: list[UUID] | None = None,
    student_id: UUID | None = None,
    student_ids: list[UUID] | None = None,
    academic_year_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[InvoiceResponse]:
    statement = _invoice_query().order_by(Invoice.issue_date.desc(), Invoice.invoice_number)
    if invoice_ids is not None:
        statement = statement.where(Invoice.id.in_(invoice_ids))
    if student_id is not None:
        statement = statement.where(Invoice.student_id == student_id)
    if student_ids is not None:
        statement = statement.where(Invoice.student_id.in_(student_ids))
    if academic_year_id is not None:
        statement = statement.where(Invoice.academic_year_id == academic_year_id)
    if invoice_ids is None:
        statement = statement.offset(offset).limit(limit)
    invoices = db.scalars(statement).all()
    balances = _invoice_balances(db, invoices)
    responses: list[InvoiceResponse] = []
    for invoice in invoices:
        paid, outstanding = balances[invoice.id]
        if invoice.cancelled_at is not None:
            outstanding = 0
        responses.append(
            InvoiceResponse(
                id=invoice.id,
                invoice_number=invoice.invoice_number,
                student_id=invoice.student_id,
                fee_assignment_id=invoice.fee_assignment_id,
                academic_year_id=invoice.academic_year_id,
                installment_number=invoice.installment_number,
                installment_name=invoice.installment_name,
                issue_date=invoice.issue_date,
                due_date=invoice.due_date,
                total_amount=invoice.total_amount,
                paid_amount=paid,
                outstanding_amount=outstanding,
                status=_invoice_status(invoice, paid, outstanding),
                items=[
                    InvoiceItemResponse.model_validate(item)
                    for item in sorted(invoice.items, key=lambda row: row.id)
                ],
                adjustments=[
                    FeeAdjustmentResponse.model_validate(adjustment)
                    for adjustment in invoice.adjustments
                ],
            )
        )
    return responses


def get_invoice(db: Session, invoice_id: UUID) -> InvoiceResponse:
    invoices = get_invoices(db, invoice_ids=[invoice_id])
    if not invoices:
        raise _not_found("Invoice not found")
    return invoices[0]


def add_invoice_adjustment(
    db: Session, actor: User, invoice_id: UUID, payload: FeeAdjustmentCreate
) -> InvoiceResponse:
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id).with_for_update())
    if invoice is None:
        raise _not_found("Invoice not found")
    if invoice.cancelled_at is not None:
        raise _conflict("Cancelled invoices cannot be adjusted")
    if payload.adjustment_type.value in CREDIT_ADJUSTMENTS:
        current = get_invoice(db, invoice.id)
        reserved = db.scalar(
            select(func.coalesce(func.sum(PaymentAllocation.amount_allocated), 0))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.invoice_id == invoice.id,
                Payment.status.in_(("CREATED", "AUTHORIZED")),
            )
        )
        available = max(0, current.outstanding_amount - int(reserved or 0))
        if payload.amount > available:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invoice credits cannot exceed the unreserved outstanding balance",
            )
    elif get_invoice(db, invoice.id).outstanding_amount == 0:
        raise _conflict("Paid invoices cannot be adjusted")
    adjustment = FeeAdjustment(
        student_fee_assignment_id=invoice.fee_assignment_id,
        invoice_id=invoice.id,
        adjustment_type=payload.adjustment_type.value,
        amount=payload.amount,
        reason=payload.reason,
        approved_by=actor.id,
    )
    db.add(adjustment)
    db.flush()
    record_school_audit(
        db,
        actor.id,
        "fee_adjustment",
        adjustment.id,
        "created",
        {"invoice_id": str(invoice.id), "type": payload.adjustment_type.value},
    )
    db.commit()
    return get_invoice(db, invoice.id)


def cancel_invoice(
    db: Session, actor: User, invoice_id: UUID, payload: InvoiceCancel
) -> InvoiceResponse:
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id).with_for_update())
    if invoice is None:
        raise _not_found("Invoice not found")
    if invoice.cancelled_at is not None:
        return get_invoice(db, invoice.id)
    if db.scalar(
        select(PaymentAllocation.id).where(PaymentAllocation.invoice_id == invoice.id).limit(1)
    ):
        raise _conflict("An invoice with payment allocations cannot be cancelled")
    invoice.cancelled_at = datetime.now(timezone.utc)
    invoice.cancellation_reason = payload.reason
    record_school_audit(
        db, actor.id, "invoice", invoice.id, "cancelled", {"reason": payload.reason}
    )
    db.commit()
    return get_invoice(db, invoice.id)


def get_my_dues(
    db: Session, actor: User, staff_student_id: UUID | None = None
) -> list[FeeDueResponse]:
    if actor.role.value == "PARENT":
        parent = db.scalar(select(Parent).where(Parent.user_id == actor.id))
        if parent is None:
            raise _not_found("No parent profile is linked to this account")
        student_ids = db.scalars(
            select(StudentGuardian.student_id).where(
                StudentGuardian.parent_id == parent.id,
                StudentGuardian.ended_at.is_(None),
            )
        ).all()
    elif actor.role.value == "STUDENT":
        student_id = db.scalar(select(Student.id).where(Student.user_id == actor.id))
        if student_id is None:
            raise _not_found("No student profile is linked to this account")
        student_ids = [student_id]
    else:
        statement = select(Student.id).order_by(Student.admission_number)
        if staff_student_id is not None:
            statement = statement.where(Student.id == staff_student_id)
        student_ids = db.scalars(statement).all()
    if not student_ids:
        return []

    students = db.scalars(
        select(Student).where(Student.id.in_(student_ids)).order_by(Student.admission_number)
    ).all()
    invoices = get_invoices(db, student_ids=student_ids, limit=10000)
    by_student: dict[UUID, list[InvoiceResponse]] = defaultdict(list)
    for invoice in invoices:
        if (
            invoice.student_id in student_ids
            and invoice.outstanding_amount > 0
            and invoice.status != InvoiceStatus.CANCELLED
        ):
            by_student[invoice.student_id].append(invoice)
    return [
        FeeDueResponse(
            student=FeeDueStudent.model_validate(student),
            invoices=by_student[student.id],
            total_outstanding=sum(invoice.outstanding_amount for invoice in by_student[student.id]),
        )
        for student in students
    ]


def assert_invoice_access(db: Session, actor: User, invoice_id: UUID) -> None:
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
    if invoice is None:
        raise _not_found("Invoice not found")
    if actor.role.value in {"SUPER_ADMIN", "ADMIN", "ACCOUNTANT"}:
        return
    if actor.role.value == "STUDENT":
        student_id = db.scalar(select(Student.id).where(Student.user_id == actor.id))
        if student_id == invoice.student_id:
            return
    if actor.role.value == "PARENT":
        parent_id = db.scalar(select(Parent.id).where(Parent.user_id == actor.id))
        linked = db.scalar(
            select(StudentGuardian.id).where(
                StudentGuardian.parent_id == parent_id,
                StudentGuardian.student_id == invoice.student_id,
                StudentGuardian.ended_at.is_(None),
            )
        )
        if linked is not None:
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this invoice",
    )
