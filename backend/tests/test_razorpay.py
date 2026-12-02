import httpx
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services.razorpay import RazorpayGateway


def test_unauthorized_provider_response_reports_invalid_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_example")
    monkeypatch.setattr(settings, "razorpay_key_secret", "test-secret")
    monkeypatch.setattr(
        httpx,
        "request",
        lambda *args, **kwargs: httpx.Response(
            401, request=httpx.Request("GET", "https://api.razorpay.com/v1/orders/order_test")
        ),
    )

    with pytest.raises(HTTPException) as error:
        RazorpayGateway().fetch_order("order_test")

    assert error.value.status_code == 503
    assert "key ID and key secret match" in error.value.detail
