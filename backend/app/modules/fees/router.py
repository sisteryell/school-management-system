from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db import get_db
from app.models.auth import User, UserRole
from app.models.school import Enrollment, EnrollmentStatus, Student, StudentStatus
from app.schemas.fees import (
    FeeAdjustmentCreate,
    FeeAssignmentCreate,
    FeeAssignmentResponse,
    FeeCategoryCreate,
    FeeCategoryResponse,
    FeeCategoryUpdate,
    FeeDueResponse,
    FeeStructureActivation,
    FeeStructureResponse,
    FeeStructureUpsert,
    FeeStudentOption,
    InvoiceCancel,
    InvoiceGenerate,
    InvoiceResponse,
)
from app.services import fee_management

router = APIRouter(prefix="/fees", tags=["fee management"])
FEE_WRITE_ROLES = (UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT)
FEE_READ_ROLES = (
    *FEE_WRITE_ROLES,
    UserRole.PARENT,
    UserRole.STUDENT,
)
fee_writer = require_roles(*FEE_WRITE_ROLES)
fee_reader = require_roles(*FEE_READ_ROLES)


@router.get("/categories", response_model=list[FeeCategoryResponse])
def list_categories(
    include_inactive: bool = False,
    _actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> list[FeeCategoryResponse]:
    return fee_management.list_categories(db, include_inactive)


@router.post(
    "/categories",
    response_model=FeeCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: FeeCategoryCreate,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeCategoryResponse:
    return fee_management.create_category(db, actor, payload)


@router.patch("/categories/{category_id}", response_model=FeeCategoryResponse)
def update_category(
    category_id: UUID,
    payload: FeeCategoryUpdate,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeCategoryResponse:
    return fee_management.update_category(db, actor, category_id, payload)


@router.get("/structures", response_model=list[FeeStructureResponse])
def list_structures(
    academic_year_id: UUID | None = None,
    class_id: UUID | None = None,
    include_inactive: bool = False,
    _actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> list[FeeStructureResponse]:
    return fee_management.list_structures(db, academic_year_id, class_id, include_inactive)


@router.post(
    "/structures",
    response_model=FeeStructureResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_structure(
    payload: FeeStructureUpsert,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeStructureResponse:
    return fee_management.create_structure(db, actor, payload)


@router.put("/structures/{structure_id}", response_model=FeeStructureResponse)
def update_structure(
    structure_id: UUID,
    payload: FeeStructureUpsert,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeStructureResponse:
    return fee_management.update_structure(db, actor, structure_id, payload)


@router.patch("/structures/{structure_id}/activation", response_model=FeeStructureResponse)
def set_structure_active(
    structure_id: UUID,
    payload: FeeStructureActivation,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeStructureResponse:
    return fee_management.set_structure_active(db, actor, structure_id, payload)


@router.get("/assignments", response_model=list[FeeAssignmentResponse])
def list_assignments(
    student_id: UUID | None = None,
    academic_year_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> list[FeeAssignmentResponse]:
    return fee_management.list_assignments(db, student_id, academic_year_id, limit, offset)


@router.get("/students", response_model=list[FeeStudentOption])
def list_fee_students(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> list[FeeStudentOption]:
    students = db.scalars(
        select(Student)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .where(
            Student.status == StudentStatus.ACTIVE.value,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        .distinct()
        .order_by(Student.admission_number)
        .offset(offset)
        .limit(limit)
    ).all()
    return [FeeStudentOption.model_validate(student) for student in students]


@router.post(
    "/assignments",
    response_model=FeeAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_assignment(
    payload: FeeAssignmentCreate,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeAssignmentResponse:
    return fee_management.create_assignment(db, actor, payload)


@router.get("/assignments/{assignment_id}", response_model=FeeAssignmentResponse)
def get_assignment(
    assignment_id: UUID,
    _actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeAssignmentResponse:
    return fee_management.get_assignment(db, assignment_id)


@router.post(
    "/assignments/{assignment_id}/adjustments",
    response_model=FeeAssignmentResponse,
)
def create_assignment_adjustment(
    assignment_id: UUID,
    payload: FeeAdjustmentCreate,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> FeeAssignmentResponse:
    return fee_management.create_assignment_adjustment(db, actor, assignment_id, payload)


@router.post("/invoices/generate", response_model=list[InvoiceResponse])
def generate_invoices(
    payload: InvoiceGenerate,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> list[InvoiceResponse]:
    return fee_management.generate_invoices(db, actor, payload.fee_assignment_id)


@router.get("/invoices", response_model=list[InvoiceResponse])
def list_invoices(
    student_id: UUID | None = None,
    academic_year_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> list[InvoiceResponse]:
    return fee_management.get_invoices(
        db,
        student_id=student_id,
        academic_year_id=academic_year_id,
        limit=limit,
        offset=offset,
    )


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: UUID,
    actor: User = Depends(fee_reader),
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    fee_management.assert_invoice_access(db, actor, invoice_id)
    return fee_management.get_invoice(db, invoice_id)


@router.post(
    "/invoices/{invoice_id}/adjustments",
    response_model=InvoiceResponse,
)
def add_invoice_adjustment(
    invoice_id: UUID,
    payload: FeeAdjustmentCreate,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    return fee_management.add_invoice_adjustment(db, actor, invoice_id, payload)


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceResponse)
def cancel_invoice(
    invoice_id: UUID,
    payload: InvoiceCancel,
    actor: User = Depends(fee_writer),
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    return fee_management.cancel_invoice(db, actor, invoice_id, payload)


@router.get("/my-dues", response_model=list[FeeDueResponse])
def my_dues(
    student_id: UUID | None = None,
    actor: User = Depends(fee_reader),
    db: Session = Depends(get_db),
) -> list[FeeDueResponse]:
    is_staff = actor.role in FEE_WRITE_ROLES
    if is_staff and student_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Staff must specify a student_id when requesting dues",
        )
    if not is_staff and student_id is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Students and parents cannot select another student",
        )
    return fee_management.get_my_dues(db, actor, student_id)
