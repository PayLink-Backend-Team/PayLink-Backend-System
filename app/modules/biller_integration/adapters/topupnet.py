
import httpx

from app.modules.biller_integration.adapters.base import (
    BaseBillerAdapter,
)
from app.modules.biller_integration.schemas import (
    BillerPaymentStatus,
    PaymentSubmission,
    PaymentSubmissionResult,
)


class TopUpNetAdapter(BaseBillerAdapter):
    """
    Adapter responsible for communicating with TopUpNet.
    Supports asynchronous REST/JSON payments and callbacks.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8003",
        timeout: float = 10.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def submit_payment(
        self,
        payment: PaymentSubmission,
    ) -> PaymentSubmissionResult:

        if payment.callback_url is None:
            raise ValueError(
                "Callback URL is required for TopUpNet payments"
            )

        payload = {
            "payment_reference": payment.payment_reference,
            "mobile_number": payment.customer_reference,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "callback_url": str(payment.callback_url),
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
            ) as client:

                response = await client.post(
                    f"{self.base_url}/api/v1/topups",
                    json=payload,
                )

        except httpx.TimeoutException:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="TopUpNet request timed out",
            )

        except httpx.RequestError as error:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"TopUpNet connection error: {error}",
            )

        if response.status_code == 202:
            try:
                data = response.json()

            except ValueError:
                return PaymentSubmissionResult(
                    payment_reference=payment.payment_reference,
                    status=BillerPaymentStatus.UNKNOWN,
                    message="Invalid response received from TopUpNet",
                )

            if data.get("status") == "accepted":
                return PaymentSubmissionResult(
                    payment_reference=payment.payment_reference,
                    status=BillerPaymentStatus.ACCEPTED,
                    provider_reference=data.get("provider_reference"),
                    message=data.get("message"),
                )

            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Unexpected TopUpNet response",
            )

        if 400 <= response.status_code < 500:
            try:
                message = response.json().get(
                    "detail",
                    "TopUpNet rejected the request",
                )

            except ValueError:
                message = "TopUpNet rejected the request"

            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.FAILED,
                message=message,
            )

        return PaymentSubmissionResult(
            payment_reference=payment.payment_reference,
            status=BillerPaymentStatus.UNKNOWN,
            message=f"Unexpected TopUpNet response: {response.status_code}",
        )

    async def check_payment_status(
        self,
        payment_reference: str,
    ) -> PaymentSubmissionResult:
        """
        Query an existing TopUpNet payment.
        This method must never submit a new top-up.
        """

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
            ) as client:

                response = await client.get(
                    f"{self.base_url}/api/v1/topups/{payment_reference}/status",
                )

        except httpx.TimeoutException:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="TopUpNet status inquiry timed out",
            )

        except httpx.RequestError as error:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"TopUpNet connection error: {error}",
            )

        if response.status_code == 404:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="TopUpNet payment not found",
            )

        if response.status_code >= 500:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"TopUpNet server error: {response.status_code}",
            )

        if response.status_code >= 400:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"TopUpNet status inquiry failed: {response.status_code}",
            )

        try:
            data = response.json()

        except ValueError:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Invalid TopUpNet status response",
            )

        provider_status = str(
            data.get("status", "")
        ).lower()

        if provider_status in ("completed", "success", "confirmed"):
            status = BillerPaymentStatus.COMPLETED

        elif provider_status in ("failed", "rejected"):
            status = BillerPaymentStatus.FAILED

        else:
            status = BillerPaymentStatus.UNKNOWN

        return PaymentSubmissionResult(
            payment_reference=payment_reference,
            status=status,
            provider_reference=data.get("provider_reference"),
            message=data.get("message"),
        )
