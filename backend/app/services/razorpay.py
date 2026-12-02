import logging
from typing import cast

import httpx
from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)
ProviderObject = dict[str, object]
RAZORPAY_API_URL = "https://api.razorpay.com/v1"


class RazorpayGateway:
    def __init__(self) -> None:
        if not settings.razorpay_key_id or not settings.razorpay_key_secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Online payments are not configured",
            )
        self._auth = (settings.razorpay_key_id, settings.razorpay_key_secret)

    @property
    def key_id(self) -> str:
        return settings.razorpay_key_id

    def create_order(self, payload: ProviderObject) -> ProviderObject:
        return self._request("POST", "/orders", json=payload)

    def fetch_payment(self, payment_id: str) -> ProviderObject:
        return self._request("GET", f"/payments/{payment_id}")

    def capture_payment(self, payment_id: str, amount: int) -> ProviderObject:
        return self._request(
            "POST",
            f"/payments/{payment_id}/capture",
            json={"amount": amount, "currency": "INR"},
        )

    def fetch_order(self, order_id: str) -> ProviderObject:
        return self._request("GET", f"/orders/{order_id}")

    def fetch_order_payments(self, order_id: str) -> ProviderObject:
        return self._request("GET", f"/orders/{order_id}/payments")

    def create_refund(
        self,
        payment_id: str,
        amount: int,
        idempotency_key: str,
        refund_id: str,
    ) -> ProviderObject:
        return self._request(
            "POST",
            f"/payments/{payment_id}/refund",
            headers={"X-Refund-Idempotency": idempotency_key},
            json={
                "amount": amount,
                "notes": {"internal_refund_id": refund_id},
            },
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: ProviderObject | None = None,
    ) -> ProviderObject:
        try:
            response = httpx.request(
                method,
                f"{RAZORPAY_API_URL}{path}",
                auth=self._auth,
                headers=headers,
                json=json,
                timeout=10.0,
            )
        except httpx.TimeoutException:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Razorpay did not respond in time",
            ) from None
        except httpx.HTTPError:
            logger.exception("Razorpay API request failed")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to contact the payment provider",
            ) from None

        if not response.is_success:
            if response.status_code == status.HTTP_401_UNAUTHORIZED:
                logger.error(
                    "Razorpay rejected the configured API credentials",
                    extra={"provider_path": path},
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        "Online payment setup is invalid. The school administrator must verify "
                        "that the Razorpay key ID and key secret match the same account and mode."
                    ),
                )
            logger.warning(
                "Razorpay API returned an unsuccessful status",
                extra={"provider_status": response.status_code, "provider_path": path},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The payment provider rejected the request",
            )
        try:
            body = response.json()
        except ValueError:
            logger.error("Razorpay API returned invalid JSON", extra={"provider_path": path})
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The payment provider returned an invalid response",
            ) from None
        if not isinstance(body, dict):
            logger.error(
                "Razorpay API returned a non-object response", extra={"provider_path": path}
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The payment provider returned an invalid response",
            )
        return cast(ProviderObject, body)
