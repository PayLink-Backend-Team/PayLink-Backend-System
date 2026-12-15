from decimal import Decimal
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.modules.biller_integration.adapters.electroco_signing import (
    ElectroCoSigner,
    from_piasters,
    to_piasters,
)
from app.modules.biller_integration.interfaces import (
    BillerAdapter,
    BillerPaymentResult,
    BillerPaymentStatus,
    BillInquiryResult,
)


class ElectroCoAdapter(BillerAdapter):

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        secret: str | None = None,
    ):
        self.signer = ElectroCoSigner(secret or settings.ELECTROCO_HMAC_SECRET)

        self.base_url = (
            base_url or settings.ELECTROCO_BASE_URL
        ).rstrip("/")

        self.timeout = (
            timeout
            if timeout is not None
            else settings.BILLER_HTTP_TIMEOUT_SECONDS
        )

    async def inquire_bill(
        self,
        customer_reference: str,
    ) -> BillInquiryResult:

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
        ) as client:

            response = await client.get(
                f"/api/v2/bills/{quote(customer_reference, safe='')}",
                auth=self.signer,
            )

            response.raise_for_status()

            data = response.json()

            return BillInquiryResult(
                amount_due=from_piasters(data["amountDuePiasters"]),
                currency=data["currency"],
                status=data["billStatus"],
            )

    async def submit_payment(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
        callback_url: str | None = None,
    ) -> BillerPaymentResult:

        payload = {
            "meterId": customer_reference,
            "amountPiasters": to_piasters(amount),
            "transactionRef": payment_reference,
        }

        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
            ) as client:

                response = await client.post(
                    "/api/v2/payments",
                    json=payload,
                    auth=self.signer,
                )

                response.raise_for_status()

                data = response.json()

                return BillerPaymentResult(
                    payment_reference=payment_reference,
                    provider_reference=data.get("providerRef"),
                    status=(
                        BillerPaymentStatus.CONFIRMED
                        if data.get("state") == "CONFIRMED"
                        else BillerPaymentStatus.UNKNOWN
                    ),
                    message=data.get("message", ""),
                )

        except httpx.TimeoutException:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="ElectroCo request timed out; payment status is unknown.",
            )

        except httpx.HTTPStatusError as exc:

            response_status = exc.response.status_code

            # A timeout response or server error may leave
            # the actual payment result uncertain.
            result_status = (
                BillerPaymentStatus.UNKNOWN
                if response_status == 408 or response_status >= 500
                else BillerPaymentStatus.FAILED
            )

            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=result_status,
                message=f"ElectroCo returned HTTP {response_status}.",
            )

        except httpx.RequestError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"ElectroCo connection error: {exc}",
            )

        except ValueError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"Invalid ElectroCo response: {exc}",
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
                    f"/api/v2/payments/{quote(payment_reference, safe='')}/status",
                    auth=self.signer,
                )

                response.raise_for_status()

                data = response.json()

                provider_status = data.get("state")

                status = (
                    BillerPaymentStatus.CONFIRMED
                    if provider_status == "CONFIRMED"
                    else BillerPaymentStatus.UNKNOWN
                )

                return BillerPaymentResult(
                    payment_reference=payment_reference,
                    provider_reference=data.get("providerRef"),
                    status=status,
                    message=data.get("message", ""),
                )

        except (httpx.HTTPError, ValueError):
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Could not determine ElectroCo payment status.",
            )
