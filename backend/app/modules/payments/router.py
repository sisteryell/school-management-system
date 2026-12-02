from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.rate_limit import enforce_rate_limit
from app.db import get_db
from app.models.auth import User, UserRole
from app.schemas.payments import (
    PaymentOrderCreate,
    PaymentOrderResponse,
    PaymentResponse,
    PaymentVerifyInput,
    RefundCreate,
    RefundResponse,
    WebhookAcknowledgement,
)
from app.services import payment_management

router = APIRouter(tags=["payments"])
parent_only = require_roles(UserRole.PARENT)
payment_read_roles = require_roles(
    UserRole.SUPER_ADMIN,
    UserRole.ADMIN,
    UserRole.ACCOUNTANT,
    UserRole.PARENT,
    UserRole.STUDENT,
)
payment_writer = require_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.ACCOUNTANT)


@router.post(
    "/payments/create-order",
    response_model=PaymentOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    request: Request,
    payload: PaymentOrderCreate,
    actor: User = Depends(parent_only),
    db: Session = Depends(get_db),
) -> PaymentOrderResponse:
    enforce_rate_limit(db, request, "payment-order", 10, 600, actor.id.hex)
    return payment_management.create_order(db, actor, payload)


@router.post("/payments/{payment_id}/verify", response_model=PaymentResponse)
def verify_payment(
    payment_id: UUID,
    payload: PaymentVerifyInput,
    request: Request,
    actor: User = Depends(parent_only),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    enforce_rate_limit(db, request, "payment-verify", 20, 600, actor.id.hex)
    return payment_management.verify_payment(
        db,
        actor,
        payment_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
    )


@router.get("/payments/history", response_model=list[PaymentResponse])
def payment_history(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(payment_read_roles),
    db: Session = Depends(get_db),
) -> list[PaymentResponse]:
    return payment_management.list_payments(db, actor, limit, offset)


@router.get("/payments/{payment_id}", response_model=PaymentResponse)
def payment_details(
    payment_id: UUID,
    actor: User = Depends(payment_read_roles),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    return payment_management.get_payment(db, actor, payment_id)


@router.post("/payments/{payment_id}/retry", response_model=PaymentOrderResponse)
def retry_payment(
    payment_id: UUID,
    actor: User = Depends(parent_only),
    db: Session = Depends(get_db),
) -> PaymentOrderResponse:
    return payment_management.retry_order(db, actor, payment_id)


@router.get("/payments/{payment_id}/receipt")
def payment_receipt(
    payment_id: UUID,
    actor: User = Depends(payment_read_roles),
    db: Session = Depends(get_db),
) -> Response:
    pdf, receipt_number = payment_management.build_receipt_pdf(db, actor, payment_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{receipt_number}.pdf"'},
    )


@router.get("/payments/{payment_id}/refunds", response_model=list[RefundResponse])
def payment_refunds(
    payment_id: UUID,
    actor: User = Depends(payment_read_roles),
    db: Session = Depends(get_db),
) -> list[RefundResponse]:
    return payment_management.list_refunds(db, actor, payment_id)


@router.post(
    "/payments/{payment_id}/refund",
    response_model=RefundResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_refund(
    payment_id: UUID,
    payload: RefundCreate,
    request: Request,
    actor: User = Depends(payment_writer),
    db: Session = Depends(get_db),
) -> RefundResponse:
    enforce_rate_limit(db, request, "payment-refund", 10, 3600, actor.id.hex)
    return payment_management.create_refund(db, actor, payment_id, payload)


@router.post("/payments/{payment_id}/reconcile", response_model=PaymentResponse)
def reconcile_payment(
    payment_id: UUID,
    _actor: User = Depends(payment_writer),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    return payment_management.reconcile_payment(db, payment_id)


@router.post("/webhooks/razorpay", response_model=WebhookAcknowledgement)
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
    x_razorpay_event_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> WebhookAcknowledgement:
    result = payment_management.process_signed_webhook(
        db,
        x_razorpay_event_id,
        x_razorpay_signature,
        await request.body(),
    )
    return WebhookAcknowledgement(status=result)
