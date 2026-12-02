import csv
import hashlib
import hmac
import json
from collections.abc import Generator
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import hash_password
from app.db import Base, get_db
from app.main import app
from app.models.auth import User, UserRole
from app.models.fees import (
    Invoice,
    Payment,
    PaymentAllocation,
    PaymentAttempt,
    Refund,
    RefundAllocation,
)
from app.models.school import Student


@pytest.fixture
def fee_database() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    def override_get_db() -> Generator[Session, None, None]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


def _account(factory: sessionmaker[Session], role: UserRole) -> User:
    with factory() as db:
        user = User(
            name=f"Test {role.value.title()}",
            email=f"{role.value.lower()}-{uuid4().hex}@example.test",
            password_hash=hash_password("test-password-123"),
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def _login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_student(
    client: TestClient, headers: dict[str, str], user_id: str | None, admission: str
) -> str:
    response = client.post(
        "/api/v1/students",
        headers=headers,
        json={
            "user_id": user_id,
            "admission_number": admission,
            "first_name": "Asha",
            "last_name": "Student",
            "date_of_birth": "2018-05-10",
            "admission_date": "2026-04-01",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_fee_student_lookup_is_minimal_and_available_to_accountants(
    fee_database: sessionmaker[Session],
) -> None:
    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    school_admin = _account(fee_database, UserRole.ADMIN)
    accountant = _account(fee_database, UserRole.ACCOUNTANT)
    with TestClient(app) as client:
        admin_headers = _login(client, admin.email)
        school_admin_headers = _login(client, school_admin.email)
        accountant_headers = _login(client, accountant.email)
        year = client.post(
            "/api/v1/academic-years",
            headers=admin_headers,
            json={
                "name": f"2026-2027-{uuid4().hex[:6]}",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": True,
            },
        )
        school_class = client.post(
            "/api/v1/classes",
            headers=admin_headers,
            json={"name": f"Class-{uuid4().hex[:6]}", "display_order": 1},
        )
        section = client.post(
            "/api/v1/sections",
            headers=admin_headers,
            json={"class_id": school_class.json()["id"], "name": "A"},
        )
        admission_number = f"ADM-{uuid4().hex[:8]}"
        student_id = _create_student(client, admin_headers, None, admission_number)
        enrollment = client.post(
            "/api/v1/enrollments",
            headers=admin_headers,
            json={
                "student_id": student_id,
                "academic_year_id": year.json()["id"],
                "class_id": school_class.json()["id"],
                "section_id": section.json()["id"],
                "roll_number": "1",
            },
        )
        assert enrollment.status_code == 201, enrollment.text

        response = client.get("/api/v1/fees/students", headers=accountant_headers)
        assert response.status_code == 200, response.text
        assert response.json() == [
            {
                "id": student_id,
                "admission_number": admission_number,
                "first_name": "Asha",
                "last_name": "Student",
            }
        ]
        assert client.get("/api/v1/fees/categories", headers=accountant_headers).status_code == 200
        assert client.get("/api/v1/fees/assignments", headers=accountant_headers).status_code == 200
        assert client.get("/api/v1/fees/invoices", headers=accountant_headers).status_code == 200
        assert (
            client.get("/api/v1/fees/categories", headers=school_admin_headers).status_code == 403
        )
        assert (
            client.get("/api/v1/fees/assignments", headers=school_admin_headers).status_code == 403
        )
        assert (
            client.get("/api/v1/fees/invoices", headers=school_admin_headers).status_code == 403
        )


def test_fee_assignments_installments_partial_payment_and_ownership(
    fee_database: sessionmaker[Session],
) -> None:
    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    school_admin = _account(fee_database, UserRole.ADMIN)
    accountant = _account(fee_database, UserRole.ACCOUNTANT)
    parent_user = _account(fee_database, UserRole.PARENT)
    unrelated_parent_user = _account(fee_database, UserRole.PARENT)
    student_user = _account(fee_database, UserRole.STUDENT)
    unrelated_student_user = _account(fee_database, UserRole.STUDENT)

    with TestClient(app) as client:
        admin_headers = _login(client, admin.email)
        school_admin_headers = _login(client, school_admin.email)
        accountant_headers = _login(client, accountant.email)
        parent_headers = _login(client, parent_user.email)
        unrelated_parent_headers = _login(client, unrelated_parent_user.email)
        student_headers = _login(client, student_user.email)
        unrelated_student_headers = _login(client, unrelated_student_user.email)

        year = client.post(
            "/api/v1/academic-years",
            headers=admin_headers,
            json={
                "name": f"2026-2027-{uuid4().hex[:6]}",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": True,
            },
        )
        assert year.status_code == 201, year.text
        class_response = client.post(
            "/api/v1/classes",
            headers=admin_headers,
            json={"name": f"Class-{uuid4().hex[:6]}", "display_order": 1},
        )
        assert class_response.status_code == 201, class_response.text
        section = client.post(
            "/api/v1/sections",
            headers=admin_headers,
            json={"class_id": class_response.json()["id"], "name": "A"},
        )
        assert section.status_code == 201, section.text
        student_id = _create_student(
            client, admin_headers, student_user.id.hex, f"ADM-{uuid4().hex[:8]}"
        )
        unrelated_student_id = _create_student(
            client, admin_headers, unrelated_student_user.id.hex, f"ADM-{uuid4().hex[:8]}"
        )
        parent = client.post(
            "/api/v1/parents",
            headers=admin_headers,
            json={"user_id": parent_user.id.hex},
        )
        unrelated_parent = client.post(
            "/api/v1/parents",
            headers=admin_headers,
            json={"user_id": unrelated_parent_user.id.hex},
        )
        assert parent.status_code == unrelated_parent.status_code == 201
        guardian = client.post(
            f"/api/v1/students/{student_id}/guardians",
            headers=admin_headers,
            json={
                "parent_id": parent.json()["id"],
                "relationship": "Mother",
                "can_pay_fees": False,
            },
        )
        assert guardian.status_code == 201, guardian.text
        enrollment = client.post(
            "/api/v1/enrollments",
            headers=admin_headers,
            json={
                "student_id": student_id,
                "academic_year_id": year.json()["id"],
                "class_id": class_response.json()["id"],
                "section_id": section.json()["id"],
                "roll_number": "1",
            },
        )
        assert enrollment.status_code == 201, enrollment.text

        category = client.post(
            "/api/v1/fees/categories",
            headers=admin_headers,
            json={"name": "Tuition", "description": "Annual tuition"},
        )
        assert category.status_code == 201, category.text
        second_category = client.post(
            "/api/v1/fees/categories",
            headers=admin_headers,
            json={"name": "Activities"},
        )
        assert second_category.status_code == 201, second_category.text
        structure_payload = {
            "academic_year_id": year.json()["id"],
            "class_id": class_response.json()["id"],
            "name": "Annual 2026-2027",
            "items": [
                {
                    "fee_category_id": second_category.json()["id"],
                    "amount": 6000,
                    "description": "Tuition",
                },
                {
                    "fee_category_id": category.json()["id"],
                    "amount": 4001,
                    "description": "Other",
                },
            ],
            "installments": [
                {
                    "installment_number": 1,
                    "name": "January",
                    "due_date": "2027-01-10",
                    "amount": 5000,
                },
                {
                    "installment_number": 2,
                    "name": "February",
                    "due_date": "2027-02-10",
                    "amount": 5001,
                },
            ],
        }
        invalid_float = {
            **structure_payload,
            "items": [
                {**structure_payload["items"][0], "amount": 6000.0},
                structure_payload["items"][1],
            ],
        }
        assert (
            client.post(
                "/api/v1/fees/structures", headers=admin_headers, json=invalid_float
            ).status_code
            == 422
        )
        structure = client.post(
            "/api/v1/fees/structures",
            headers=admin_headers,
            json=structure_payload,
        )
        assert structure.status_code == 201, structure.text
        assert structure.json()["total_amount"] == 10001

        assignment_response = client.post(
            "/api/v1/fees/assignments",
            headers=accountant_headers,
            json={
                "student_id": student_id,
                "fee_structure_id": structure.json()["id"],
            },
        )
        assert assignment_response.status_code == 201, assignment_response.text
        assignment_id = assignment_response.json()["id"]
        assert (
            client.post(
                "/api/v1/fees/assignments",
                headers=school_admin_headers,
                json={
                    "student_id": student_id,
                    "fee_structure_id": structure.json()["id"],
                },
            ).status_code
            == 403
        )
        duplicate_assignment = client.post(
            "/api/v1/fees/assignments",
            headers=accountant_headers,
            json={
                "student_id": student_id,
                "fee_structure_id": structure.json()["id"],
            },
        )
        assert duplicate_assignment.status_code == 409
        competition_category = client.post(
            "/api/v1/fees/categories",
            headers=admin_headers,
            json={"name": f"Competition-{uuid4().hex[:8]}"},
        )
        assert competition_category.status_code == 201, competition_category.text
        competition_structure = client.post(
            "/api/v1/fees/structures",
            headers=admin_headers,
            json={
                "academic_year_id": year.json()["id"],
                "class_id": class_response.json()["id"],
                "name": "Competition Fee",
                "items": [
                    {
                        "fee_category_id": competition_category.json()["id"],
                        "amount": 2500,
                        "description": "Annual competition",
                    }
                ],
                "installments": [
                    {
                        "installment_number": 1,
                        "name": "Competition",
                        "due_date": "2027-03-10",
                        "amount": 2500,
                    }
                ],
            },
        )
        assert competition_structure.status_code == 201, competition_structure.text
        competition_assignment = client.post(
            "/api/v1/fees/assignments",
            headers=accountant_headers,
            json={
                "student_id": student_id,
                "fee_structure_id": competition_structure.json()["id"],
            },
        )
        assert competition_assignment.status_code == 201, competition_assignment.text
        assert competition_assignment.json()["academic_year_id"] == year.json()["id"]
        active_assignments = client.get(
            "/api/v1/fees/assignments",
            headers=accountant_headers,
            params={"student_id": student_id, "academic_year_id": year.json()["id"]},
        )
        assert active_assignments.status_code == 200
        assert len([row for row in active_assignments.json() if row["status"] == "ACTIVE"]) == 2
        duplicate_competition_assignment = client.post(
            "/api/v1/fees/assignments",
            headers=accountant_headers,
            json={
                "student_id": student_id,
                "fee_structure_id": competition_structure.json()["id"],
            },
        )
        assert duplicate_competition_assignment.status_code == 409

        adjustment = client.post(
            f"/api/v1/fees/assignments/{assignment_id}/adjustments",
            headers=accountant_headers,
            json={"adjustment_type": "SCHOLARSHIP", "amount": 1000, "reason": "Merit"},
        )
        assert adjustment.status_code == 200, adjustment.text
        assert adjustment.json()["discount_amount"] == 1000
        assert adjustment.json()["net_amount"] == 9001

        generated = client.post(
            "/api/v1/fees/invoices/generate",
            headers=accountant_headers,
            json={"fee_assignment_id": assignment_id},
        )
        assert generated.status_code == 200, generated.text
        invoices = sorted(generated.json(), key=lambda row: row["installment_number"])
        assert [invoice["total_amount"] for invoice in invoices] == [4500, 4501]
        assert [invoice["installment_name"] for invoice in invoices] == ["January", "February"]
        assert sum(invoice["total_amount"] for invoice in invoices) == 9001
        assert all(
            sum(item["amount"] for item in invoice["items"]) == invoice["total_amount"]
            for invoice in invoices
        )
        repeated_generation = client.post(
            "/api/v1/fees/invoices/generate",
            headers=accountant_headers,
            json={"fee_assignment_id": assignment_id},
        )
        assert repeated_generation.status_code == 200
        assert {row["id"] for row in repeated_generation.json()} == {row["id"] for row in invoices}
        competition_invoices = client.post(
            "/api/v1/fees/invoices/generate",
            headers=accountant_headers,
            json={"fee_assignment_id": competition_assignment.json()["id"]},
        )
        assert competition_invoices.status_code == 200, competition_invoices.text
        assert len(competition_invoices.json()) == 1
        assert competition_invoices.json()[0]["total_amount"] == 2500
        frozen_structure = client.put(
            f"/api/v1/fees/structures/{structure.json()['id']}",
            headers=admin_headers,
            json=structure_payload,
        )
        assert frozen_structure.status_code == 409

        first_invoice_id = invoices[0]["id"]
        second_invoice_id = invoices[1]["id"]
        cancelled = client.post(
            f"/api/v1/fees/invoices/{second_invoice_id}/cancel",
            headers=accountant_headers,
            json={"reason": "Schedule corrected"},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
        assert cancelled.json()["outstanding_amount"] == 0
        late_fee = client.post(
            f"/api/v1/fees/invoices/{first_invoice_id}/adjustments",
            headers=accountant_headers,
            json={"adjustment_type": "LATE_FINE", "amount": 250, "reason": "Late charge"},
        )
        assert late_fee.status_code == 200, late_fee.text
        with fee_database() as db:
            captured = Payment(
                student_id=UUID(student_id),
                payer_user_id=parent_user.id,
                amount=1000,
                payment_method="RAZORPAY",
                status="CAPTURED",
                paid_at=datetime.now(timezone.utc),
            )
            failed = Payment(
                student_id=UUID(student_id),
                payer_user_id=parent_user.id,
                amount=3500,
                payment_method="RAZORPAY",
                status="FAILED",
            )
            db.add_all([captured, failed])
            db.flush()
            db.add_all(
                [
                    PaymentAllocation(
                        payment_id=captured.id,
                        invoice_id=UUID(first_invoice_id),
                        amount_allocated=1000,
                    ),
                    PaymentAllocation(
                        payment_id=failed.id,
                        invoice_id=UUID(first_invoice_id),
                        amount_allocated=3500,
                    ),
                ]
            )
            db.commit()

        invoice = client.get(f"/api/v1/fees/invoices/{first_invoice_id}", headers=parent_headers)
        assert invoice.status_code == 200, invoice.text
        assert invoice.json()["paid_amount"] == 1000
        assert invoice.json()["outstanding_amount"] == 3750
        assert invoice.json()["status"] == "PARTIAL"
        cannot_cancel_paid_invoice = client.post(
            f"/api/v1/fees/invoices/{first_invoice_id}/cancel",
            headers=admin_headers,
            json={"reason": "Cannot erase payment history"},
        )
        assert cannot_cancel_paid_invoice.status_code == 409
        assert (
            client.get(
                f"/api/v1/fees/invoices/{first_invoice_id}",
                headers=unrelated_parent_headers,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/fees/invoices/{first_invoice_id}",
                headers=unrelated_student_headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/fees/categories",
                headers=parent_headers,
                json={"name": "Not allowed"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/fees/invoices/{first_invoice_id}", headers=student_headers
            ).status_code
            == 200
        )
        dues = client.get("/api/v1/fees/my-dues", headers=parent_headers)
        assert dues.status_code == 200, dues.text
        assert len(dues.json()) == 1
        assert dues.json()[0]["student"]["id"] == student_id
        assert dues.json()[0]["total_outstanding"] == 6250
        due_invoice_ids = {row["id"] for row in dues.json()[0]["invoices"]}
        assert due_invoice_ids == {first_invoice_id, competition_invoices.json()[0]["id"]}
        assert all(row["student_id"] == student_id for row in dues.json()[0]["invoices"])
        assert unrelated_student_id != student_id


def test_fee_routes_require_auth_and_reject_invalid_money(
    fee_database: sessionmaker[Session],
) -> None:
    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    with TestClient(app) as client:
        assert client.get("/api/v1/fees/categories").status_code == 401
        headers = _login(client, admin.email)
        invalid = client.post(
            "/api/v1/fees/structures",
            headers=headers,
            json={
                "academic_year_id": str(uuid4()),
                "class_id": str(uuid4()),
                "name": "Bad structure",
                "items": [
                    {"fee_category_id": str(uuid4()), "amount": -50},
                ],
                "installments": [
                    {
                        "installment_number": 1,
                        "name": "First",
                        "due_date": "2027-01-01",
                        "amount": 50,
                    }
                ],
            },
        )
        assert invalid.status_code == 422


def _create_payment_invoice(
    client: TestClient,
    admin_headers: dict[str, str],
    parent_user: User,
    can_pay_fees: bool = True,
) -> tuple[str, str]:
    year = client.post(
        "/api/v1/academic-years",
        headers=admin_headers,
        json={
            "name": f"Pay-{uuid4().hex[:8]}",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_current": True,
        },
    )
    assert year.status_code == 201, year.text
    school_class = client.post(
        "/api/v1/classes",
        headers=admin_headers,
        json={"name": f"Payment-{uuid4().hex[:8]}", "display_order": 1},
    )
    assert school_class.status_code == 201, school_class.text
    section = client.post(
        "/api/v1/sections",
        headers=admin_headers,
        json={"class_id": school_class.json()["id"], "name": "A"},
    )
    assert section.status_code == 201, section.text
    student_id = _create_student(client, admin_headers, None, f"PAY-{uuid4().hex[:8]}")
    parent = client.post(
        "/api/v1/parents",
        headers=admin_headers,
        json={"user_id": parent_user.id.hex},
    )
    assert parent.status_code == 201, parent.text
    guardian = client.post(
        f"/api/v1/students/{student_id}/guardians",
        headers=admin_headers,
        json={
            "parent_id": parent.json()["id"],
            "relationship": "Parent",
            "can_pay_fees": can_pay_fees,
        },
    )
    assert guardian.status_code == 201, guardian.text
    enrollment = client.post(
        "/api/v1/enrollments",
        headers=admin_headers,
        json={
            "student_id": student_id,
            "academic_year_id": year.json()["id"],
            "class_id": school_class.json()["id"],
            "section_id": section.json()["id"],
            "roll_number": "1",
        },
    )
    assert enrollment.status_code == 201, enrollment.text
    category = client.post(
        "/api/v1/fees/categories",
        headers=admin_headers,
        json={"name": f"Tuition-{uuid4().hex[:8]}"},
    )
    assert category.status_code == 201, category.text
    structure = client.post(
        "/api/v1/fees/structures",
        headers=admin_headers,
        json={
            "academic_year_id": year.json()["id"],
            "class_id": school_class.json()["id"],
            "name": "Payment Test Structure",
            "items": [
                {"fee_category_id": category.json()["id"], "amount": 5000},
            ],
            "installments": [
                {
                    "installment_number": 1,
                    "name": "First",
                    "due_date": "2027-01-10",
                    "amount": 5000,
                }
            ],
        },
    )
    assert structure.status_code == 201, structure.text
    assignment = client.post(
        "/api/v1/fees/assignments",
        headers=admin_headers,
        json={"student_id": student_id, "fee_structure_id": structure.json()["id"]},
    )
    assert assignment.status_code == 201, assignment.text
    invoices = client.post(
        "/api/v1/fees/invoices/generate",
        headers=admin_headers,
        json={"fee_assignment_id": assignment.json()["id"]},
    )
    assert invoices.status_code == 200, invoices.text
    return student_id, invoices.json()[0]["id"]


class _FakeRazorpayGateway:
    key_id = "rzp_test_public"

    def __init__(self) -> None:
        self.order_count = 0
        self.orders: dict[str, dict[str, object]] = {}
        self.payments: dict[str, dict[str, object]] = {}
        self.refund_count = 0

    def create_order(self, payload: dict[str, object]) -> dict[str, object]:
        self.order_count += 1
        order = {
            "id": f"order_test_{self.order_count}",
            "amount": payload["amount"],
            "currency": payload["currency"],
            "status": "created",
        }
        self.orders[str(order["id"])] = order
        return order

    def fetch_order(self, order_id: str) -> dict[str, object]:
        return self.orders[order_id]

    def fetch_payment(self, payment_id: str) -> dict[str, object]:
        return self.payments[payment_id]

    def capture_payment(self, payment_id: str, amount: int) -> dict[str, object]:
        payment = self.payments[payment_id]
        payment.update({"amount": amount, "status": "captured"})
        return payment

    def fetch_order_payments(self, order_id: str) -> dict[str, object]:
        return {
            "items": [
                payment for payment in self.payments.values() if payment.get("order_id") == order_id
            ]
        }

    def create_refund(
        self,
        payment_id: str,
        amount: int,
        idempotency_key: str,
        refund_id: str,
    ) -> dict[str, object]:
        self.refund_count += 1
        return {
            "id": f"rfnd_test_{self.refund_count}",
            "payment_id": payment_id,
            "amount": amount,
            "status": "processed",
            "notes": {"internal_refund_id": refund_id},
        }


def _sign_webhook(secret: str, payload: dict[str, object]) -> bytes:
    return (
        hmac.new(
            secret.encode(),
            json.dumps(payload, separators=(",", ":")).encode(),
            hashlib.sha256,
        )
        .hexdigest()
        .encode()
    )


def _post_webhook(client: TestClient, event_id: str, payload: dict[str, object], secret: str):
    body = json.dumps(payload, separators=(",", ":")).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/v1/webhooks/razorpay",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Event-Id": event_id,
            "X-Razorpay-Signature": signature,
        },
    )


def test_razorpay_order_reserves_partial_invoice_amount_and_is_idempotent(
    fee_database: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import payment_management

    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    parent_user = _account(fee_database, UserRole.PARENT)
    gateway = _FakeRazorpayGateway()
    monkeypatch.setattr(payment_management, "RazorpayGateway", lambda: gateway)
    monkeypatch.setattr(settings, "razorpay_key_secret", "test-checkout-secret")

    with TestClient(app) as client:
        admin_headers = _login(client, admin.email)
        parent_headers = _login(client, parent_user.email)
        _, invoice_id = _create_payment_invoice(client, admin_headers, parent_user)
        body = {
            "allocations": [{"invoice_id": invoice_id, "amount": 2000}],
            "idempotency_key": uuid4().hex,
        }
        order = client.post("/api/v1/payments/create-order", headers=parent_headers, json=body)
        assert order.status_code == 201, order.text
        assert order.json()["amount"] == 2000
        assert order.json()["currency"] == "INR"
        assert order.json()["order_id"] == "order_test_1"

        repeated = client.post("/api/v1/payments/create-order", headers=parent_headers, json=body)
        assert repeated.status_code == 201, repeated.text
        assert repeated.json()["payment_id"] == order.json()["payment_id"]
        assert gateway.order_count == 1

        over_reserved = client.post(
            "/api/v1/payments/create-order",
            headers=parent_headers,
            json={
                "allocations": [{"invoice_id": invoice_id, "amount": 3001}],
                "idempotency_key": uuid4().hex,
            },
        )
        assert over_reserved.status_code == 409
        invoice = client.get(f"/api/v1/fees/invoices/{invoice_id}", headers=parent_headers).json()
        assert invoice["paid_amount"] == 0
        assert invoice["outstanding_amount"] == 5000

        invalid_signature = client.post(
            f"/api/v1/payments/{order.json()['payment_id']}/verify",
            headers=parent_headers,
            json={
                "razorpay_payment_id": "pay_invalid",
                "razorpay_signature": "0" * 64,
            },
        )
        assert invalid_signature.status_code == 400


def test_webhook_retry_capture_refund_and_receipt_are_idempotent(
    fee_database: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import payment_management

    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    parent_user = _account(fee_database, UserRole.PARENT)
    gateway = _FakeRazorpayGateway()
    monkeypatch.setattr(payment_management, "RazorpayGateway", lambda: gateway)
    monkeypatch.setattr(settings, "razorpay_key_secret", "test-checkout-secret")
    monkeypatch.setattr(settings, "razorpay_webhook_secret", "test-webhook-secret")

    with TestClient(app) as client:
        admin_headers = _login(client, admin.email)
        parent_headers = _login(client, parent_user.email)
        _, invoice_id = _create_payment_invoice(client, admin_headers, parent_user)
        created = client.post(
            "/api/v1/payments/create-order",
            headers=parent_headers,
            json={
                "allocations": [{"invoice_id": invoice_id, "amount": 2000}],
                "idempotency_key": uuid4().hex,
            },
        )
        assert created.status_code == 201, created.text
        payment_id = created.json()["payment_id"]
        order_id = created.json()["order_id"]

        failed_event: dict[str, object] = {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_failed",
                        "order_id": order_id,
                        "amount": 2000,
                        "currency": "INR",
                        "status": "failed",
                    }
                }
            },
        }
        invalid_webhook = client.post(
            "/api/v1/webhooks/razorpay",
            content=json.dumps(failed_event).encode(),
            headers={
                "X-Razorpay-Event-Id": "evt_invalid",
                "X-Razorpay-Signature": "0" * 64,
            },
        )
        assert invalid_webhook.status_code == 400
        failed = _post_webhook(client, "evt_failed_1", failed_event, "test-webhook-secret")
        assert failed.status_code == 200, failed.text
        history = client.get("/api/v1/payments/history", headers=parent_headers).json()
        assert history[0]["status"] == "CREATED"
        assert history[0]["attempts"][0]["status"] == "FAILED"

        retry = client.post(f"/api/v1/payments/{payment_id}/retry", headers=parent_headers)
        assert retry.status_code == 200, retry.text
        assert retry.json()["order_id"] == order_id

        captured_payment = {
            "id": "pay_captured",
            "order_id": order_id,
            "amount": 2000,
            "currency": "INR",
            "status": "captured",
        }
        captured_event: dict[str, object] = {
            "event": "payment.captured",
            "payload": {"payment": {"entity": captured_payment}},
        }
        captured = _post_webhook(client, "evt_captured_1", captured_event, "test-webhook-secret")
        assert captured.status_code == 200, captured.text
        duplicate = _post_webhook(client, "evt_captured_1", captured_event, "test-webhook-secret")
        assert duplicate.status_code == 200
        assert duplicate.json()["status"] == "duplicate"

        invoice = client.get(f"/api/v1/fees/invoices/{invoice_id}", headers=parent_headers).json()
        assert invoice["paid_amount"] == 2000
        assert invoice["outstanding_amount"] == 3000
        payment = client.get(f"/api/v1/payments/{payment_id}", headers=parent_headers).json()
        assert payment["status"] == "CAPTURED"
        assert payment["receipt_number"].startswith("RCPT-")
        verify_signature = hmac.new(
            b"test-checkout-secret",
            f"{order_id}|pay_captured".encode(),
            hashlib.sha256,
        ).hexdigest()
        verified = client.post(
            f"/api/v1/payments/{payment_id}/verify",
            headers=parent_headers,
            json={
                "razorpay_payment_id": "pay_captured",
                "razorpay_signature": verify_signature,
            },
        )
        assert verified.status_code == 200
        assert verified.json()["status"] == "CAPTURED"
        receipt = client.get(f"/api/v1/payments/{payment_id}/receipt", headers=parent_headers)
        assert receipt.status_code == 200
        assert receipt.content.startswith(b"%PDF")

        refund = client.post(
            f"/api/v1/payments/{payment_id}/refund",
            headers=admin_headers,
            json={
                "allocations": [
                    {"payment_allocation_id": payment["allocations"][0]["id"], "amount": 1000}
                ],
                "reason": "Duplicate fee payment",
                "idempotency_key": uuid4().hex,
            },
        )
        assert refund.status_code == 201, refund.text
        assert refund.json()["status"] == "PROCESSED"
        refund_event: dict[str, object] = {
            "event": "refund.created",
            "payload": {
                "refund": {
                    "entity": {
                        "id": "rfnd_test_1",
                        "payment_id": "pay_captured",
                        "amount": 1000,
                        "status": "pending",
                        "notes": {"internal_refund_id": refund.json()["id"].replace("-", "")},
                    }
                }
            },
        }
        refund_webhook = _post_webhook(
            client, "evt_refund_created", refund_event, "test-webhook-secret"
        )
        assert refund_webhook.status_code == 200, refund_webhook.text
        assert (
            client.get(f"/api/v1/payments/{payment_id}/refunds", headers=admin_headers).json()[0][
                "status"
            ]
            == "PROCESSED"
        )
        invoice_after_refund = client.get(
            f"/api/v1/fees/invoices/{invoice_id}", headers=parent_headers
        ).json()
        assert invoice_after_refund["paid_amount"] == 1000
        assert invoice_after_refund["outstanding_amount"] == 4000


def test_parent_without_fee_permission_cannot_create_payment_order(
    fee_database: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import payment_management

    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    parent_user = _account(fee_database, UserRole.PARENT)
    gateway = _FakeRazorpayGateway()
    monkeypatch.setattr(payment_management, "RazorpayGateway", lambda: gateway)

    with TestClient(app) as client:
        admin_headers = _login(client, admin.email)
        parent_headers = _login(client, parent_user.email)
        _, invoice_id = _create_payment_invoice(
            client, admin_headers, parent_user, can_pay_fees=False
        )
        response = client.post(
            "/api/v1/payments/create-order",
            headers=parent_headers,
            json={
                "allocations": [{"invoice_id": invoice_id, "amount": 1000}],
                "idempotency_key": uuid4().hex,
            },
        )
        assert response.status_code == 403
        assert gateway.order_count == 0


def test_financial_reports_net_refunds_and_restrict_access(
    fee_database: sessionmaker[Session],
) -> None:
    admin = _account(fee_database, UserRole.SUPER_ADMIN)
    school_admin = _account(fee_database, UserRole.ADMIN)
    accountant = _account(fee_database, UserRole.ACCOUNTANT)
    parent_user = _account(fee_database, UserRole.PARENT)
    student_user = _account(fee_database, UserRole.STUDENT)
    other_student_user = _account(fee_database, UserRole.STUDENT)
    with TestClient(app) as client:
        admin_headers = _login(client, admin.email)
        school_admin_headers = _login(client, school_admin.email)
        accountant_headers = _login(client, accountant.email)
        parent_headers = _login(client, parent_user.email)
        student_headers = _login(client, student_user.email)
        other_student_headers = _login(client, other_student_user.email)
        student_id, invoice_id = _create_payment_invoice(client, admin_headers, parent_user)
        _create_student(
            client,
            admin_headers,
            other_student_user.id.hex,
            f"OTHER-{uuid4().hex[:8]}",
        )
        with fee_database() as db:
            student = db.get(Student, UUID(student_id))
            assert student is not None
            student.user_id = student_user.id
            student.admission_number = "@SUM(1,1)"
            student.first_name = "=HYPERLINK(\"https://example.test\",\"open\")"
            invoice = db.get(Invoice, UUID(invoice_id))
            assert invoice is not None
            payment = Payment(
                student_id=student.id,
                payer_user_id=parent_user.id,
                amount=2000,
                payment_method="RAZORPAY",
                razorpay_payment_id="pay_report_captured",
                status="CAPTURED",
                paid_at=datetime.now(timezone.utc),
            )
            failed_payment = Payment(
                student_id=student.id,
                payer_user_id=parent_user.id,
                amount=1000,
                payment_method="RAZORPAY",
                status="CREATED",
            )
            db.add_all([payment, failed_payment])
            db.flush()
            allocation = PaymentAllocation(
                payment_id=payment.id,
                invoice_id=invoice.id,
                amount_allocated=2000,
            )
            db.add(allocation)
            db.flush()
            refund = Refund(
                payment_id=payment.id,
                amount=500,
                status="PROCESSED",
                reason="Test refund",
                idempotency_key=uuid4().hex,
            )
            db.add(refund)
            db.flush()
            db.add(
                RefundAllocation(
                    refund_id=refund.id,
                    payment_allocation_id=allocation.id,
                    amount=500,
                )
            )
            db.add(
                PaymentAttempt(
                    payment_id=failed_payment.id,
                    razorpay_order_id="order_report_failed",
                    razorpay_payment_id="pay_report_failed",
                    status="FAILED",
                    failure_reason="Test failure",
                )
            )
            db.add(
                PaymentAllocation(
                    payment_id=failed_payment.id,
                    invoice_id=invoice.id,
                    amount_allocated=1000,
                )
            )
            db.commit()
            academic_year_id = invoice.academic_year_id
            report_date = datetime.now(timezone.utc).date().isoformat()

        assert client.get("/api/v1/reports/dashboard", headers=parent_headers).status_code == 403
        assert (
            client.get("/api/v1/reports/dashboard", headers=school_admin_headers).status_code
            == 403
        )
        assert (
            client.get("/api/v1/reports/dashboard", headers=accountant_headers).status_code == 200
        )
        dashboard = client.get("/api/v1/reports/dashboard", headers=admin_headers)
        assert dashboard.status_code == 200, dashboard.text
        summary = dashboard.json()
        assert summary["active_students"] == 1
        assert summary["fee_demand"] == 5000
        assert summary["collected_amount"] == 2000
        assert summary["refund_amount"] == 500
        assert summary["net_collection"] == 1500
        assert summary["outstanding_amount"] == 3500
        assert summary["failed_transactions"] == 1
        assert summary["payment_methods"] == [
            {
                "payment_method": "RAZORPAY",
                "collected_amount": 2000,
                "refund_amount": 500,
                "net_amount": 1500,
            }
        ]

        collection = client.get(
            "/api/v1/reports/class-wise-collection",
            headers=admin_headers,
            params={"academic_year_id": str(academic_year_id)},
        )
        assert collection.status_code == 200, collection.text
        assert collection.json()[0]["net_amount"] == 1500
        assert collection.json()[0]["outstanding_amount"] == 3500

        daily = client.get(
            "/api/v1/reports/daily-collection",
            headers=admin_headers,
            params={
                "academic_year_id": str(academic_year_id),
                "from_date": report_date,
                "to_date": report_date,
            },
        )
        assert daily.status_code == 200, daily.text
        assert len(daily.json()) == 1
        assert daily.json()[0]["net_amount"] == 1500

        monthly = client.get(
            "/api/v1/reports/monthly-collection",
            headers=admin_headers,
            params={
                "academic_year_id": str(academic_year_id),
                "year": datetime.now(timezone.utc).year,
            },
        )
        assert monthly.status_code == 200, monthly.text
        assert len(monthly.json()) == 12
        current_month = datetime.now(timezone.utc).strftime("%Y-%m")
        this_month = next(row for row in monthly.json() if row["period"] == current_month)
        assert this_month["net_amount"] == 1500

        ledger = client.get(
            "/api/v1/reports/student-ledger",
            headers=admin_headers,
            params={"student_id": student_id, "academic_year_id": str(academic_year_id)},
        )
        assert ledger.status_code == 200, ledger.text
        assert ledger.json()["entries"][0]["outstanding_amount"] == 3500

        pending = client.get(
            "/api/v1/reports/pending-fees",
            headers=admin_headers,
            params={"academic_year_id": str(academic_year_id)},
        )
        assert pending.status_code == 200, pending.text
        assert pending.json()["total"] == 1
        assert pending.json()["items"][0]["outstanding_amount"] == 3500

        export = client.get(
            "/api/v1/reports/fee-collection/export",
            headers=admin_headers,
            params={"academic_year_id": str(academic_year_id)},
        )
        assert export.status_code == 200, export.text
        assert "CAPTURED_PAYMENT" in export.text
        assert "PROCESSED_REFUND" in export.text
        assert "-500" in export.text
        csv_rows = list(csv.DictReader(export.text.splitlines()))
        assert csv_rows[0]["admission_number"] == "'@SUM(1,1)"
        assert csv_rows[0]["student_name"].startswith("'=HYPERLINK(")

        student_history = client.get("/api/v1/payments/history", headers=student_headers)
        assert student_history.status_code == 200, student_history.text
        assert len(student_history.json()) == 2
        assert (
            client.get("/api/v1/payments/history", headers=other_student_headers).json() == []
        )
        payment_id = student_history.json()[0]["id"]
        assert (
            client.get(
                f"/api/v1/payments/{payment_id}",
                headers=other_student_headers,
            ).status_code
            == 403
        )
