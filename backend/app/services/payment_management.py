import hashlib
import hmac
import io
import json
import logging
from datetime import datetime, timezone
from typing import cast
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.auth import User, UserRole
from app.models.fees import (
    Invoice,
    Payment,
    PaymentAllocation,
    PaymentAttempt,
    Receipt,
    Refund,
    RefundAllocation,
    WebhookEvent,
)
from app.models.school import AuditLog, Parent, Student, StudentGuardian
from app.schemas.payments import (
    PaymentOrderCreate,
    PaymentOrderResponse,
    PaymentResponse,
    RefundCreate,
    RefundResponse,
)
from app.services import fee_management
from app.services.razorpay import ProviderObject, RazorpayGateway

logger = logging.getLogger(__name__)
PAYMENT_WRITER_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.ACCOUNTANT)
RESERVED_PAYMENT_STATUSES = ("CREATED", "AUTHORIZED")


def create_order(db: Session, actor: User, payload: PaymentOrderCreate) -> PaymentOrderResponse:
    if actor.role != UserRole.PARENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only parents can pay fees"
        )
    existing = db.scalar(
        select(Payment)
        .options(selectinload(Payment.attempts))
        .where(
            Payment.payer_user_id == actor.id,
            Payment.idempotency_key == payload.idempotency_key,
        )
        .with_for_update()
    )
    requested_allocations = {item.invoice_id: item.amount for item in payload.allocations}
    if existing is not None:
        _assert_can_pay_invoices(db, actor, list(requested_allocations))
        actual_allocations = {
            row.invoice_id: row.amount_allocated
            for row in db.scalars(
                select(PaymentAllocation).where(PaymentAllocation.payment_id == existing.id)
            ).all()
        }
        if actual_allocations != requested_allocations:
            raise _conflict("This idempotency key was already used for a different payment")
        if not existing.razorpay_order_id:
            raise _conflict("The payment order is still being prepared; retry shortly")
        return _order_response(existing, RazorpayGateway().key_id)

    invoice_ids = list(requested_allocations)
    invoices = db.scalars(
        select(Invoice).where(Invoice.id.in_(invoice_ids)).order_by(Invoice.id).with_for_update()
    ).all()
    if len(invoices) != len(invoice_ids):
        raise _not_found("One or more invoices were not found")
    if len({invoice.student_id for invoice in invoices}) != 1:
        raise _invalid("One payment order can cover invoices for only one student")
    student_id = invoices[0].student_id
    _assert_can_pay_invoices(db, actor, invoice_ids)
    if any(invoice.cancelled_at is not None for invoice in invoices):
        raise _conflict("Cancelled invoices cannot be paid")
    existing = db.scalar(
        select(Payment)
        .options(selectinload(Payment.attempts))
        .where(
            Payment.payer_user_id == actor.id,
            Payment.idempotency_key == payload.idempotency_key,
        )
        .with_for_update()
    )
    if existing is not None:
        actual_allocations = {
            row.invoice_id: row.amount_allocated
            for row in db.scalars(
                select(PaymentAllocation).where(PaymentAllocation.payment_id == existing.id)
            ).all()
        }
        if actual_allocations != requested_allocations:
            raise _conflict("This idempotency key was already used for a different payment")
        if not existing.razorpay_order_id:
            raise _conflict("The payment order is still being prepared; retry shortly")
        return _order_response(existing, RazorpayGateway().key_id)

    responses = fee_management.get_invoices(db, invoice_ids=invoice_ids)
    balances = {row.id: row.outstanding_amount for row in responses}
    reserved = dict(
        db.execute(
            select(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount_allocated))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.invoice_id.in_(invoice_ids),
                Payment.status.in_(RESERVED_PAYMENT_STATUSES),
            )
            .group_by(PaymentAllocation.invoice_id)
        ).all()
    )
    amount = 0
    for invoice_id, requested_amount in requested_allocations.items():
        available = max(0, balances.get(invoice_id, 0) - int(reserved.get(invoice_id, 0) or 0))
        if requested_amount > available:
            raise _conflict("A requested invoice amount exceeds its available balance")
        amount += requested_amount
    if amount < 100:
        raise _invalid("Razorpay orders must be at least ₹1.00")

    gateway = RazorpayGateway()
    payment = Payment(
        id=uuid4(),
        student_id=student_id,
        payer_user_id=actor.id,
        amount=amount,
        payment_method="RAZORPAY",
        idempotency_key=payload.idempotency_key,
        status="CREATED",
    )
    db.add(payment)
    db.flush()
    db.add_all(
        PaymentAllocation(
            payment_id=payment.id,
            invoice_id=invoice_id,
            amount_allocated=allocated,
        )
        for invoice_id, allocated in requested_allocations.items()
    )
    db.flush()

    receipt = f"p{payment.id.hex}"
    try:
        provider_order = gateway.create_order(
            {
                "amount": amount,
                "currency": "INR",
                "receipt": receipt,
                "notes": {"internal_payment_id": payment.id.hex},
            }
        )
    except HTTPException:
        db.rollback()
        raise
    order_id = _string(provider_order.get("id"))
    if (
        not order_id
        or _integer(provider_order.get("amount")) != amount
        or provider_order.get("currency") != "INR"
    ):
        db.rollback()
        logger.error("Razorpay order response did not match the internal payment")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The payment provider returned an invalid order",
        )
    payment.razorpay_order_id = order_id
    db.add(
        PaymentAttempt(
            payment_id=payment.id,
            razorpay_order_id=order_id,
            status="CREATED",
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("A payment order could not be created; retry with the same idempotency key")
    db.refresh(payment)
    return _order_response(payment, gateway.key_id)


def verify_payment(
    db: Session, actor: User, payment_id: UUID, razorpay_payment_id: str, signature: str
) -> PaymentResponse:
    payment = _payment_by_id(db, payment_id, lock=False)
    _assert_payment_access(db, actor, payment)
    if payment.razorpay_order_id is None:
        raise _conflict("Payment order is not available")
    if not settings.razorpay_key_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Online payments are not configured",
        )
    expected_signature = hmac.new(
        settings.razorpay_key_secret.encode(),
        f"{payment.razorpay_order_id}|{razorpay_payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, signature):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment signature verification failed",
        )
    if payment.status == "CAPTURED":
        if payment.razorpay_payment_id != razorpay_payment_id:
            raise _conflict("This order was already paid with a different payment")
        return _payment_response(payment)

    gateway = RazorpayGateway()
    provider_payment = gateway.fetch_payment(razorpay_payment_id)
    _validate_provider_payment(payment, provider_payment)
    provider_status = provider_payment.get("status")
    if provider_status == "authorized":
        try:
            provider_payment = gateway.capture_payment(razorpay_payment_id, payment.amount)
        except HTTPException:
            provider_payment = gateway.fetch_payment(razorpay_payment_id)
            _validate_provider_payment(payment, provider_payment)
            if provider_payment.get("status") != "captured":
                raise
    if provider_payment.get("status") != "captured":
        _record_attempt_from_provider(db, payment, provider_payment, "FAILED")
        db.commit()
        raise _conflict("Razorpay has not captured this payment")
    _validate_provider_payment(payment, provider_payment)
    return _finalize_capture(db, payment.id, provider_payment, actor.id)


def retry_order(db: Session, actor: User, payment_id: UUID) -> PaymentOrderResponse:
    payment = _payment_by_id(db, payment_id, lock=False)
    _assert_payment_access(db, actor, payment)
    if actor.role != UserRole.PARENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only parents can pay fees"
        )
    if payment.status not in RESERVED_PAYMENT_STATUSES or not payment.razorpay_order_id:
        raise _conflict("This payment order is not available for retry")
    gateway = RazorpayGateway()
    provider_order = gateway.fetch_order(payment.razorpay_order_id)
    if (
        _string(provider_order.get("id")) != payment.razorpay_order_id
        or _integer(provider_order.get("amount")) != payment.amount
        or provider_order.get("currency") != "INR"
    ):
        logger.error("Razorpay order did not match the saved payment")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The saved payment order could not be verified with Razorpay.",
        )
    if provider_order.get("status") == "paid":
        reconcile_payment(db, payment.id)
        raise _conflict("This payment may already be complete. Refresh your payment history.")
    if provider_order.get("status") not in {"created", "attempted"}:
        raise _conflict("This payment order can no longer be resumed.")
    return _order_response(payment, gateway.key_id)


def get_payment(db: Session, actor: User, payment_id: UUID) -> PaymentResponse:
    payment = _payment_by_id(db, payment_id, lock=False)
    _assert_payment_access(db, actor, payment)
    return _payment_response(payment)


def list_payments(db: Session, actor: User, limit: int, offset: int) -> list[PaymentResponse]:
    if actor.role == UserRole.PARENT:
        statement = select(Payment).where(Payment.payer_user_id == actor.id)
    elif actor.role == UserRole.STUDENT:
        student_id = db.scalar(select(Student.id).where(Student.user_id == actor.id))
        if student_id is None:
            raise _not_found("No student profile is linked to this account")
        statement = select(Payment).where(Payment.student_id == student_id)
    elif actor.role in PAYMENT_WRITER_ROLES:
        statement = select(Payment)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Payment history is restricted"
        )
    payments = db.scalars(
        _payment_query(statement)
        .order_by(Payment.created_at.desc(), Payment.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [_payment_response(payment) for payment in payments]


def reconcile_payment(db: Session, payment_id: UUID) -> PaymentResponse:
    payment = _payment_by_id(db, payment_id, lock=False)
    if payment.status == "CAPTURED" or not payment.razorpay_order_id:
        return _payment_response(payment)
    gateway = RazorpayGateway()
    provider_list = gateway.fetch_order_payments(payment.razorpay_order_id).get("items")
    provider_payments = (
        [cast(ProviderObject, item) for item in provider_list if isinstance(item, dict)]
        if isinstance(provider_list, list)
        else []
    )
    seen_payment_ids: set[str] = set()
    for provider_payment in provider_payments:
        provider_payment_id = _string(provider_payment.get("id"))
        if provider_payment_id:
            seen_payment_ids.add(provider_payment_id)
        _validate_provider_payment(payment, provider_payment)
        if provider_payment.get("status") == "authorized" and provider_payment_id:
            try:
                provider_payment = gateway.capture_payment(provider_payment_id, payment.amount)
            except HTTPException:
                provider_payment = gateway.fetch_payment(provider_payment_id)
        if provider_payment.get("status") == "captured":
            _validate_provider_payment(payment, provider_payment)
            return _finalize_capture(db, payment.id, provider_payment, None)
        if provider_payment.get("status") == "failed":
            _record_attempt_from_provider(db, payment, provider_payment, "FAILED")
            db.commit()

    for attempt in payment.attempts:
        if not attempt.razorpay_payment_id or attempt.razorpay_payment_id in seen_payment_ids:
            continue
        provider_payment = gateway.fetch_payment(attempt.razorpay_payment_id)
        _validate_provider_payment(payment, provider_payment)
        if provider_payment.get("status") == "authorized":
            try:
                provider_payment = gateway.capture_payment(
                    attempt.razorpay_payment_id, payment.amount
                )
            except HTTPException:
                provider_payment = gateway.fetch_payment(attempt.razorpay_payment_id)
        if provider_payment.get("status") == "captured":
            _validate_provider_payment(payment, provider_payment)
            return _finalize_capture(db, payment.id, provider_payment, None)
        if provider_payment.get("status") == "failed":
            _record_attempt_from_provider(db, payment, provider_payment, "FAILED")
            db.commit()
    return _payment_response(_payment_by_id(db, payment.id, lock=False))


def create_refund(
    db: Session, actor: User, payment_id: UUID, payload: RefundCreate
) -> RefundResponse:
    if actor.role not in PAYMENT_WRITER_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Refunds are restricted")
    allocations = {item.payment_allocation_id: item.amount for item in payload.allocations}
    amount = sum(allocations.values())
    refund = db.scalar(
        select(Refund)
        .options(selectinload(Refund.allocations))
        .where(Refund.payment_id == payment_id, Refund.idempotency_key == payload.idempotency_key)
        .with_for_update()
    )
    if refund is None:
        payment = _payment_by_id(db, payment_id, lock=True)
        if payment.status != "CAPTURED" or not payment.razorpay_payment_id:
            raise _conflict("Only captured payments can be refunded")
        payment_allocations = db.scalars(
            select(PaymentAllocation)
            .where(PaymentAllocation.payment_id == payment.id)
            .with_for_update()
        ).all()
        by_id = {row.id: row for row in payment_allocations}
        if set(allocations) - set(by_id):
            raise _invalid("Refund allocations must belong to this payment")
        if amount > payment.amount:
            raise _invalid("Refund amount exceeds the captured payment")
        _validate_refund_capacity(db, payment, allocations, by_id)
        refund = Refund(
            id=uuid4(),
            payment_id=payment.id,
            amount=amount,
            status="CREATED",
            reason=payload.reason,
            idempotency_key=payload.idempotency_key,
        )
        db.add(refund)
        db.flush()
        db.add(
            AuditLog(
                actor_user_id=actor.id,
                entity_type="refund",
                entity_id=refund.id,
                action="initiated",
                details={"amount": amount, "payment_id": str(payment.id)},
            )
        )
        db.add_all(
            RefundAllocation(
                refund_id=refund.id,
                payment_allocation_id=allocation_id,
                amount=allocated,
            )
            for allocation_id, allocated in allocations.items()
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise _conflict(
                "Refund request could not be recorded; retry with the same key"
            ) from None
    else:
        existing_splits = {row.payment_allocation_id: row.amount for row in refund.allocations}
        if (
            existing_splits != allocations
            or refund.reason != payload.reason
            or refund.amount != amount
        ):
            raise _conflict("This idempotency key was already used for a different refund")
        if refund.status in ("PROCESSED", "FAILED"):
            return _refund_response(refund)

    payment = _payment_by_id(db, payment_id, lock=False)
    if payment.razorpay_payment_id is None:
        raise _conflict("Captured provider payment is not available")
    provider_refund = RazorpayGateway().create_refund(
        payment.razorpay_payment_id,
        amount,
        payload.idempotency_key,
        refund.id.hex,
    )
    _apply_refund_provider_state(db, refund.id, provider_refund)
    db.commit()
    return _refund_response(_refund_by_id(db, refund.id))


def list_refunds(db: Session, actor: User, payment_id: UUID) -> list[RefundResponse]:
    payment = _payment_by_id(db, payment_id, lock=False)
    _assert_payment_access(db, actor, payment)
    refunds = db.scalars(
        select(Refund)
        .options(selectinload(Refund.allocations))
        .where(Refund.payment_id == payment_id)
        .order_by(Refund.created_at.desc(), Refund.id)
    ).all()
    return [_refund_response(refund) for refund in refunds]


def process_signed_webhook(
    db: Session, provider_event_id: str | None, signature: str | None, raw_body: bytes
) -> str:
    secret = settings.razorpay_webhook_secret
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Razorpay webhook verification is not configured",
        )
    if not provider_event_id or len(provider_event_id) > 128 or not signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook headers"
        )
    if len(raw_body) > 1_000_000:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Webhook payload is too large",
        )
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook signature"
        )
    try:
        payload = json.loads(raw_body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook payload"
        ) from None
    if not isinstance(payload, dict) or not isinstance(payload.get("event"), str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook payload"
        )

    event_type = cast(str, payload["event"])
    existing = db.scalar(
        select(WebhookEvent)
        .where(WebhookEvent.provider_event_id == provider_event_id)
        .with_for_update()
    )
    if existing is not None and existing.processing_status == "PROCESSED":
        return "duplicate"
    if existing is not None and existing.processing_status == "PROCESSING":
        started_at = existing.updated_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        age_seconds = (datetime.now(timezone.utc) - started_at).total_seconds()
        if age_seconds < 120:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="This webhook event is already being processed",
            )
    if existing is None:
        event = WebhookEvent(
            provider_event_id=provider_event_id,
            event_type=event_type,
            payload=cast(dict[str, object], payload),
            processing_status="PROCESSING",
        )
        db.add(event)
    else:
        event = existing
        event.event_type = event_type
        event.payload = cast(dict[str, object], payload)
        event.processing_status = "PROCESSING"
        event.processing_error = None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.scalar(
            select(WebhookEvent).where(WebhookEvent.provider_event_id == provider_event_id)
        )
        if duplicate is not None and duplicate.processing_status == "PROCESSED":
            return "duplicate"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook event could not be claimed for processing",
        ) from None

    try:
        _process_webhook_event(db, event_type, cast(dict[str, object], payload))
        event = db.scalar(
            select(WebhookEvent).where(WebhookEvent.provider_event_id == provider_event_id)
        )
        if event is not None:
            event.processing_status = "PROCESSED"
            event.processed_at = datetime.now(timezone.utc)
            event.processing_error = None
        db.commit()
    except Exception:
        db.rollback()
        event = db.scalar(
            select(WebhookEvent).where(WebhookEvent.provider_event_id == provider_event_id)
        )
        if event is not None:
            event.processing_status = "FAILED"
            event.processing_error = "Processing failed; retry or reconcile the payment"
            db.commit()
        logger.exception("Razorpay webhook processing failed", extra={"event_type": event_type})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook processing failed",
        ) from None
    return "accepted"


def build_receipt_pdf(db: Session, actor: User, payment_id: UUID) -> tuple[bytes, str]:
    payment = _payment_by_id(db, payment_id, lock=False)
    _assert_payment_access(db, actor, payment)
    if payment.status != "CAPTURED" or payment.receipt is None:
        raise _conflict("A receipt is available only for captured payments")
    payer = db.get(User, payment.payer_user_id)
    student = payment.allocations[0].invoice.student if payment.allocations else None
    if payer is None or student is None:
        raise _conflict("Receipt details are unavailable")
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    pdf.setTitle(f"Fee receipt {payment.receipt.receipt_number}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(48, height - 56, "School Fee Receipt")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(48, height - 82, f"Receipt: {payment.receipt.receipt_number}")
    pdf.drawString(
        48, height - 98, f"Payment date: {payment.paid_at or payment.created_at:%Y-%m-%d %H:%M UTC}"
    )
    pdf.drawString(48, height - 114, f"Payer: {payer.name}")
    pdf.drawString(
        48,
        height - 130,
        f"Student: {student.first_name} {student.last_name} ({student.admission_number})",
    )
    pdf.drawString(48, height - 158, "Invoice")
    pdf.drawString(360, height - 158, "Allocated (INR)")
    y = height - 176
    for allocation in payment.allocations:
        pdf.drawString(48, y, allocation.invoice.invoice_number)
        pdf.drawRightString(450, y, _format_inr(allocation.amount_allocated))
        y -= 18
    pdf.line(48, y - 4, width - 48, y - 4)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(48, y - 24, "Total captured")
    pdf.drawRightString(450, y - 24, f"INR {_format_inr(payment.amount)}")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(
        48, y - 52, "This receipt confirms a captured payment. Keep it for your records."
    )
    pdf.save()
    return buffer.getvalue(), payment.receipt.receipt_number


def _process_webhook_event(db: Session, event_type: str, payload: dict[str, object]) -> None:
    if event_type in ("payment.failed", "payment.authorized", "payment.captured", "order.paid"):
        entity = _event_entity(payload, "payment")
        if entity is None:
            raise ValueError("Payment entity is missing from webhook")
        _handle_payment_webhook(db, event_type, entity, payload)
    elif event_type in ("refund.created", "refund.processed", "refund.failed"):
        entity = _event_entity(payload, "refund")
        if entity is None:
            raise ValueError("Refund entity is missing from webhook")
        _handle_refund_webhook(db, event_type, entity)
    else:
        logger.info("Ignoring unsupported Razorpay webhook event", extra={"event_type": event_type})


def _handle_payment_webhook(
    db: Session, event_type: str, entity: ProviderObject, payload: dict[str, object]
) -> None:
    payment_id = _string(entity.get("id"))
    order = _event_entity(payload, "order")
    order_id = _string(entity.get("order_id")) or (_string(order.get("id")) if order else None)
    if not payment_id or not order_id:
        raise ValueError("Payment identifiers are missing from webhook")
    payment = _payment_by_order(db, order_id)
    if payment is None:
        logger.warning("Ignoring webhook for an unknown Razorpay order")
        return
    if event_type == "payment.failed":
        _validate_provider_payment(payment, entity, check_status=False)
        _record_attempt_from_provider(db, payment, entity, "FAILED")
        return

    if event_type in ("payment.captured", "order.paid") and entity.get("status") == "captured":
        _validate_provider_payment(payment, entity)
        _finalize_capture(db, payment.id, entity, None, commit=False)
        return

    gateway = RazorpayGateway()
    current = gateway.fetch_payment(payment_id)
    _validate_provider_payment(payment, current)
    if current.get("status") == "captured":
        _finalize_capture(
            db,
            payment.id,
            current,
            None,
            commit=False,
        )
        return
    if current.get("status") == "authorized":
        _record_attempt_from_provider(db, payment, current, "AUTHORIZED")
        try:
            captured = gateway.capture_payment(payment_id, payment.amount)
        except HTTPException:
            captured = gateway.fetch_payment(payment_id)
        _validate_provider_payment(payment, captured)
        if captured.get("status") == "captured":
            _finalize_capture(db, payment.id, captured, None, commit=False)
        return
    if current.get("status") == "failed":
        _record_attempt_from_provider(db, payment, current, "FAILED")


def _handle_refund_webhook(db: Session, event_type: str, entity: ProviderObject) -> None:
    provider_refund_id = _string(entity.get("id"))
    provider_payment_id = _string(entity.get("payment_id"))
    amount = _integer(entity.get("amount"))
    if not provider_refund_id or not provider_payment_id or amount <= 0:
        raise ValueError("Refund identifiers or amount are missing from webhook")
    notes = entity.get("notes")
    internal_refund_id = (
        _string(notes.get("internal_refund_id")) if isinstance(notes, dict) else None
    )
    refund = None
    if internal_refund_id:
        try:
            refund = _refund_by_id(db, UUID(hex=internal_refund_id), required=False)
        except ValueError:
            refund = None
    if refund is None:
        refund = db.scalar(
            select(Refund).where(Refund.razorpay_refund_id == provider_refund_id).with_for_update()
        )
    payment = _payment_by_provider_payment(db, provider_payment_id)
    if payment is None:
        provider_payment = RazorpayGateway().fetch_payment(provider_payment_id)
        order_id = _string(provider_payment.get("order_id"))
        payment = _payment_by_order(db, order_id) if order_id else None
        if payment is not None and provider_payment.get("status") == "captured":
            _finalize_capture(db, payment.id, provider_payment, None, commit=False)
    if payment is None:
        raise ValueError("No internal payment matches the Razorpay refund")
    payment = _payment_by_id(db, payment.id, lock=True)
    if refund is None:
        refund = db.scalar(
            select(Refund)
            .where(
                Refund.payment_id == payment.id,
                Refund.amount == amount,
                Refund.razorpay_refund_id.is_(None),
                Refund.status.in_(("CREATED", "PENDING")),
            )
            .order_by(Refund.created_at)
            .with_for_update()
        )
    if refund is None:
        refund = _record_external_refund(db, payment, provider_refund_id, amount, event_type)
    if refund.payment_id != payment.id or refund.amount != amount:
        raise ValueError("Razorpay refund details do not match the internal refund")
    status_value = {
        "refund.created": "PENDING",
        "refund.processed": "PROCESSED",
        "refund.failed": "FAILED",
    }[event_type]
    _set_refund_status(db, refund, status_value)
    if refund.razorpay_refund_id not in (None, provider_refund_id):
        raise ValueError("Razorpay refund ID does not match the internal refund")
    refund.razorpay_refund_id = provider_refund_id


def _record_external_refund(
    db: Session, payment: Payment, provider_refund_id: str, amount: int, event_type: str
) -> Refund:
    if payment.status != "CAPTURED":
        raise ValueError("Razorpay refund is linked to a payment that is not captured")
    payment_allocations = db.scalars(
        select(PaymentAllocation)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.payment_id == payment.id)
        .order_by(Invoice.due_date, Invoice.invoice_number, PaymentAllocation.id)
        .with_for_update()
    ).all()
    remaining = amount
    selected: list[tuple[PaymentAllocation, int]] = []
    for allocation in payment_allocations:
        already_refunded = db.scalar(
            select(func.coalesce(func.sum(RefundAllocation.amount), 0))
            .join(Refund, Refund.id == RefundAllocation.refund_id)
            .where(
                RefundAllocation.payment_allocation_id == allocation.id,
                Refund.status.in_(("CREATED", "PENDING", "PROCESSED")),
            )
        )
        capacity = max(0, allocation.amount_allocated - int(already_refunded or 0))
        allocated = min(remaining, capacity)
        if allocated:
            selected.append((allocation, allocated))
            remaining -= allocated
        if remaining == 0:
            break
    if remaining:
        raise ValueError("Razorpay refund exceeds the remaining refundable allocation")
    refund = Refund(
        id=uuid4(),
        payment_id=payment.id,
        razorpay_refund_id=provider_refund_id,
        amount=amount,
        status="PENDING"
        if event_type == "refund.created"
        else ("PROCESSED" if event_type == "refund.processed" else "FAILED"),
        reason="Refund initiated outside the school payment portal",
        idempotency_key=f"webhook:{provider_refund_id}",
    )
    db.add(refund)
    db.flush()
    db.add_all(
        RefundAllocation(
            refund_id=refund.id,
            payment_allocation_id=allocation.id,
            amount=allocated,
        )
        for allocation, allocated in selected
    )
    db.flush()
    return refund


def _finalize_capture(
    db: Session,
    payment_id: UUID,
    provider_payment: ProviderObject,
    actor_id: UUID | None,
    commit: bool = True,
) -> PaymentResponse:
    payment = _payment_by_id(db, payment_id, lock=True)
    _validate_provider_payment(payment, provider_payment)
    provider_payment_id = _string(provider_payment.get("id"))
    if not provider_payment_id:
        raise ValueError("Captured provider payment has no ID")
    if payment.status == "CAPTURED":
        if payment.razorpay_payment_id != provider_payment_id:
            raise _conflict("This payment order was already captured by another payment")
        return _payment_response(payment)
    if payment.status == "CANCELLED":
        raise _conflict("Cancelled payment orders cannot be captured")
    if sum(row.amount_allocated for row in payment.allocations) != payment.amount:
        raise ValueError("Payment allocations do not match the authorized amount")

    payment.status = "CAPTURED"
    payment.razorpay_payment_id = provider_payment_id
    payment.paid_at = datetime.now(timezone.utc)
    _record_attempt_from_provider(db, payment, provider_payment, "CAPTURED")
    if payment.receipt is None:
        db.add(
            Receipt(
                receipt_number=f"RCPT-{payment.id.hex.upper()}",
                payment_id=payment.id,
            )
        )
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            entity_type="payment",
            entity_id=payment.id,
            action="captured",
            details={"amount": payment.amount, "currency": "INR"},
        )
    )
    if commit:
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            payment = _payment_by_id(db, payment_id, lock=False)
            if payment.status == "CAPTURED" and payment.razorpay_payment_id == provider_payment_id:
                return _payment_response(payment)
            raise _conflict(
                "Payment could not be finalized; reconcile it before retrying"
            ) from None
    return _payment_response(_payment_by_id(db, payment_id, lock=False))


def _record_attempt_from_provider(
    db: Session, payment: Payment, provider_payment: ProviderObject, target_status: str
) -> None:
    provider_payment_id = _string(provider_payment.get("id"))
    if not provider_payment_id:
        return
    attempt = db.scalar(
        select(PaymentAttempt)
        .where(PaymentAttempt.razorpay_payment_id == provider_payment_id)
        .with_for_update()
    )
    if attempt is None:
        attempt = db.scalar(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.payment_id == payment.id,
                PaymentAttempt.razorpay_payment_id.is_(None),
            )
            .order_by(PaymentAttempt.created_at)
            .with_for_update()
        )
    if attempt is None:
        attempt = PaymentAttempt(
            payment_id=payment.id,
            razorpay_order_id=payment.razorpay_order_id or "",
            razorpay_payment_id=provider_payment_id,
            status=target_status,
        )
        db.add(attempt)
    else:
        if attempt.payment_id != payment.id:
            raise ValueError("Razorpay payment ID is already linked to another order")
        attempt.razorpay_payment_id = provider_payment_id
        if _attempt_status_rank(target_status) >= _attempt_status_rank(attempt.status):
            attempt.status = target_status
        if target_status == "FAILED" and attempt.status == "FAILED":
            attempt.failure_reason = "Payment attempt failed"
        elif target_status == "CAPTURED" and attempt.status == "CAPTURED":
            attempt.failure_reason = None
    if target_status == "AUTHORIZED" and payment.status == "CREATED":
        payment.status = "AUTHORIZED"


def _apply_refund_provider_state(
    db: Session, refund_id: UUID, provider_refund: ProviderObject
) -> None:
    refund = _refund_by_id(db, refund_id)
    provider_id = _string(provider_refund.get("id"))
    provider_status = _string(provider_refund.get("status"))
    if not provider_id or _integer(provider_refund.get("amount")) != refund.amount:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The payment provider returned an invalid refund",
        )
    payment = db.get(Payment, refund.payment_id)
    if payment is None or _string(provider_refund.get("payment_id")) != payment.razorpay_payment_id:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The payment provider returned a refund for a different payment",
        )
    status_value = {
        "pending": "PENDING",
        "processed": "PROCESSED",
        "failed": "FAILED",
    }.get(provider_status)
    if status_value is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The payment provider returned an unknown refund status",
        )
    refund.razorpay_refund_id = provider_id
    _set_refund_status(db, refund, status_value)


def _set_refund_status(db: Session, refund: Refund, target: str) -> None:
    ranks = {"CREATED": 0, "PENDING": 1, "FAILED": 2, "PROCESSED": 3}
    was_processed = refund.status == "PROCESSED"
    if ranks[target] >= ranks[refund.status]:
        refund.status = target
    if refund.status == "PROCESSED" and not was_processed:
        db.add(
            AuditLog(
                actor_user_id=None,
                entity_type="refund",
                entity_id=refund.id,
                action="processed",
                details={"amount": refund.amount, "payment_id": str(refund.payment_id)},
            )
        )


def _validate_refund_capacity(
    db: Session,
    payment: Payment,
    requested: dict[UUID, int],
    payment_allocations: dict[UUID, PaymentAllocation],
) -> None:
    for allocation_id, amount in requested.items():
        allocation = payment_allocations[allocation_id]
        reserved_or_refunded = db.scalar(
            select(func.coalesce(func.sum(RefundAllocation.amount), 0))
            .join(Refund, Refund.id == RefundAllocation.refund_id)
            .where(
                RefundAllocation.payment_allocation_id == allocation_id,
                Refund.status.in_(("CREATED", "PENDING", "PROCESSED")),
            )
        )
        remaining = allocation.amount_allocated - int(reserved_or_refunded or 0)
        if amount > remaining:
            raise _invalid("Refund amount exceeds the remaining amount allocated to an invoice")
    payment_refunded = db.scalar(
        select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.payment_id == payment.id,
            Refund.status.in_(("CREATED", "PENDING", "PROCESSED")),
        )
    )
    if sum(requested.values()) + int(payment_refunded or 0) > payment.amount:
        raise _invalid("Total refunds cannot exceed the captured payment")


def _assert_can_pay_invoices(db: Session, actor: User, invoice_ids: list[UUID]) -> None:
    if not invoice_ids:
        raise _invalid("At least one invoice is required")
    rows = db.execute(
        select(Invoice.id, Invoice.student_id)
        .where(Invoice.id.in_(invoice_ids))
        .order_by(Invoice.id)
    ).all()
    if len(rows) != len(invoice_ids):
        raise _not_found("One or more invoices were not found")
    student_ids = {row.student_id for row in rows}
    if len(student_ids) != 1:
        raise _invalid("One payment order can cover invoices for only one student")
    student_id = next(iter(student_ids))
    parent = db.scalar(select(Parent).where(Parent.user_id == actor.id))
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No parent profile is linked to this account",
        )
    allowed = db.scalar(
        select(StudentGuardian.id)
        .where(
            StudentGuardian.parent_id == parent.id,
            StudentGuardian.student_id == student_id,
            StudentGuardian.can_pay_fees.is_(True),
            StudentGuardian.ended_at.is_(None),
        )
        .with_for_update()
    )
    if allowed is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to pay fees for this student",
        )


def _assert_payment_access(db: Session, actor: User, payment: Payment) -> None:
    if actor.role in PAYMENT_WRITER_ROLES or (
        actor.role == UserRole.PARENT and payment.payer_user_id == actor.id
    ):
        return
    if actor.role == UserRole.STUDENT:
        student_id = db.scalar(select(Student.id).where(Student.user_id == actor.id))
        if student_id == payment.student_id:
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="Payment access is restricted"
    )


def _payment_query(statement=None):
    query = select(Payment) if statement is None else statement
    return query.options(
        selectinload(Payment.allocations).selectinload(PaymentAllocation.invoice),
        selectinload(Payment.attempts),
        selectinload(Payment.receipt),
    )


def _payment_by_id(db: Session, payment_id: UUID, lock: bool) -> Payment:
    statement = _payment_query(select(Payment).where(Payment.id == payment_id))
    if lock:
        statement = statement.with_for_update()
    payment = db.scalar(statement)
    if payment is None:
        raise _not_found("Payment not found")
    return payment


def _payment_by_order(db: Session, order_id: str) -> Payment | None:
    return db.scalar(_payment_query(select(Payment).where(Payment.razorpay_order_id == order_id)))


def _payment_by_provider_payment(db: Session, provider_payment_id: str) -> Payment | None:
    return db.scalar(
        _payment_query(
            select(Payment)
            .outerjoin(PaymentAttempt, PaymentAttempt.payment_id == Payment.id)
            .where(
                (Payment.razorpay_payment_id == provider_payment_id)
                | (PaymentAttempt.razorpay_payment_id == provider_payment_id)
            )
        )
    )


def _validate_provider_payment(
    payment: Payment, provider_payment: ProviderObject, check_status: bool = True
) -> None:
    if (
        _string(provider_payment.get("order_id")) != payment.razorpay_order_id
        or _integer(provider_payment.get("amount")) != payment.amount
        or provider_payment.get("currency") != "INR"
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Razorpay payment details do not match this order",
        )
    if check_status and provider_payment.get("status") not in ("authorized", "captured", "failed"):
        raise _conflict("Razorpay payment is not in a verifiable state")


def _payment_response(payment: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=payment.id,
        student_id=payment.student_id,
        amount=payment.amount,
        currency="INR",
        payment_method=payment.payment_method,
        razorpay_order_id=payment.razorpay_order_id,
        razorpay_payment_id=payment.razorpay_payment_id,
        status=payment.status,
        paid_at=payment.paid_at,
        created_at=payment.created_at,
        receipt_number=payment.receipt.receipt_number if payment.receipt else None,
        allocations=[
            {
                "id": row.id,
                "invoice_id": row.invoice_id,
                "invoice_number": row.invoice.invoice_number,
                "amount_allocated": row.amount_allocated,
            }
            for row in payment.allocations
        ],
        attempts=[
            {
                "razorpay_payment_id": row.razorpay_payment_id,
                "status": row.status,
                "failure_reason": row.failure_reason,
                "created_at": row.created_at,
            }
            for row in sorted(payment.attempts, key=lambda attempt: attempt.created_at)
        ],
    )


def _order_response(payment: Payment, key_id: str) -> PaymentOrderResponse:
    return PaymentOrderResponse(
        payment_id=payment.id,
        order_id=payment.razorpay_order_id or "",
        key_id=key_id,
        amount=payment.amount,
        currency="INR",
        status=payment.status,
    )


def _refund_by_id(db: Session, refund_id: UUID, required: bool = True) -> Refund | None:
    refund = db.scalar(
        select(Refund)
        .options(selectinload(Refund.allocations))
        .where(Refund.id == refund_id)
        .with_for_update()
    )
    if refund is None and required:
        raise _not_found("Refund not found")
    return refund


def _refund_response(refund: Refund) -> RefundResponse:
    return RefundResponse(
        id=refund.id,
        payment_id=refund.payment_id,
        amount=refund.amount,
        status=refund.status,
        reason=refund.reason,
        created_at=refund.created_at,
        allocations=[
            {
                "payment_allocation_id": allocation.payment_allocation_id,
                "amount": allocation.amount,
            }
            for allocation in refund.allocations
        ],
    )


def _event_entity(payload: dict[str, object], name: str) -> ProviderObject | None:
    event_payload = payload.get("payload")
    if not isinstance(event_payload, dict):
        return None
    named_payload = event_payload.get(name)
    if not isinstance(named_payload, dict):
        return None
    entity = named_payload.get("entity")
    return cast(ProviderObject, entity) if isinstance(entity, dict) else None


def _attempt_status_rank(value: str) -> int:
    return {"CREATED": 0, "FAILED": 1, "CANCELLED": 1, "AUTHORIZED": 2, "CAPTURED": 3}.get(value, 0)


def _string(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _integer(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else -1


def _format_inr(amount: int) -> str:
    return f"{amount // 100:,}.{amount % 100:02d}"


def _not_found(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _invalid(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=message)
