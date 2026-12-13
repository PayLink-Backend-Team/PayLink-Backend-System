from decimal import Decimal
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.modules.biller_integration.interfaces import (
    BillerAdapter,
    BillerPaymentResult,
    BillerPaymentStatus,
)


class TopUpNetAdapter(BillerAdapter):

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        callback_url: str | None = None,
    ):
        self.base_url = (
            base_url or settings.TOPUPNET_BASE_URL
        ).rstrip("/")

        self.timeout = (
            timeout
            if timeout is not None
            else settings.BILLER_HTTP_TIMEOUT_SECONDS
        )

        self.callback_url = (
            callback_url or settings.TOPUPNET_CALLBACK_URL
        )

    @staticmethod
    def _map_status(provider_status: str) -> BillerPaymentStatus:

        status_mapping = {
            "accepted": BillerPaymentStatus.ACCEPTED,
            "success": BillerPaymentStatus.CONFIRMED,
            "failed": BillerPaymentStatus.FAILED,
        }

        return status_mapping.get(
            provider_status.lower(),
            BillerPaymentStatus.UNKNOWN,
        )

    async def submit_payment(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
        callback_url: str | None = None,
    ) -> BillerPaymentResult:

        payload = {
            "payment_reference": payment_reference,
            "mobile_number": customer_reference,
            "amount": str(amount),
            "currency": "EGP",
            "callback_url": callback_url or self.callback_url,
        }

        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
            ) as client:

                response = await client.post(
                    "/api/v1/topups",
                    json=payload,
                )

                response.raise_for_status()

                data = response.json()

                return BillerPaymentResult(
                    payment_reference=payment_reference,
                    provider_reference=data.get("provider_reference"),
                    status=self._map_status(data.get("status", "")),
                    message=data.get("message", ""),
                )

        except httpx.TimeoutException:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="TopUpNet request timed out; payment status is unknown.",
            )

        except httpx.HTTPStatusError as exc:

            status_code = exc.response.status_code

            result_status = (
                BillerPaymentStatus.FAILED
                if 400 <= status_code < 500
                else BillerPaymentStatus.UNKNOWN
            )

            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=result_status,
                message=f"TopUpNet returned HTTP {status_code}.",
            )

        except httpx.RequestError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"TopUpNet connection error: {exc}",
            )

        except ValueError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"Invalid TopUpNet response: {exc}",
            )

    async def get_payment_status(
        self,
        payment_reference: str,
    ) -> BillerPaymentResult:

        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
            ) as client:

                response = await client.get(
                    f"/api/v1/topups/{quote(payment_reference, safe='')}/status"
                )

                response.raise_for_status()

                data = response.json()

                return BillerPaymentResult(
                    payment_reference=payment_reference,
                    provider_reference=data.get("provider_reference"),
                    status=self._map_status(data.get("status", "")),
                    message=data.get("message", ""),
                )

        except httpx.HTTPError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"Could not determine TopUpNet payment status: {exc}",
            )

        except ValueError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"Invalid TopUpNet response: {exc}",
            )
