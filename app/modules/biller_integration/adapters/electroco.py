from urllib.parse import quote

import httpx

from app.modules.biller_integration.adapters.base import (
    BaseBillerAdapter,
    BaseBillInquiryAdapter,
)
from app.modules.biller_integration.schemas import (
    BillerPaymentStatus,
    BillInquiryRequest,
    BillInquiryResult,
    PaymentSubmission,
    PaymentSubmissionResult,
)


class ElectroCoAdapter(
    BaseBillerAdapter,
    BaseBillInquiryAdapter,
):
    """
    Adapter responsible for communicating with ElectroCo REST API.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8001",
        timeout: float = 10.0,
        mock_scenario: str | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.mock_scenario = mock_scenario

    # --------------------------------------------------
    # Bill Inquiry
    # --------------------------------------------------

    async def inquire_bill(
        self,
        request: BillInquiryRequest,
    ) -> BillInquiryResult:

        meter_number = quote(
            request.customer_reference,
            safe="",
        )

        async with httpx.AsyncClient(
            timeout=self.timeout,
        ) as client:

            response = await client.get(
                f"{self.base_url}/api/v1/bills/{meter_number}"
            )

            response.raise_for_status()

            data = response.json()

        return BillInquiryResult(
            customer_reference=data["meter_number"],
            amount_due=data["amount_due"],
            currency=data["currency"],
            status=data["status"],
        )

    # --------------------------------------------------
    # Payment Submission
    # --------------------------------------------------

    async def submit_payment(
        self,
        payment: PaymentSubmission,
    ) -> PaymentSubmissionResult:

        payload = {
            "meter_number": payment.customer_reference,
            "amount": str(payment.amount),
            "payment_reference": payment.payment_reference,
        }

        headers = {}

        if self.mock_scenario:
            headers["X-Mock-Scenario"] = self.mock_scenario

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
            ) as client:

                response = await client.post(
                    f"{self.base_url}/api/v1/payments",
                    json=payload,
                    headers=headers or None,
                )

        except httpx.TimeoutException:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="ElectroCo request timed out",
            )

        except httpx.RequestError as error:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"ElectroCo connection error: {error}",
            )

        if response.status_code == 200:
            try:
                data = response.json()

            except ValueError:
                return PaymentSubmissionResult(
                    payment_reference=payment.payment_reference,
                    status=BillerPaymentStatus.UNKNOWN,
                    message="Invalid response received from ElectroCo",
                )

            if data.get("status") == "CONFIRMED":
                return PaymentSubmissionResult(
                    payment_reference=payment.payment_reference,
                    status=BillerPaymentStatus.COMPLETED,
                    provider_reference=data.get("provider_reference"),
                    message=data.get("message"),
                )

            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Unexpected payment response from ElectroCo",
            )

        if 400 <= response.status_code < 500:
            try:
                message = response.json().get(
                    "detail",
                    "ElectroCo rejected the payment",
                )

            except ValueError:
                message = "ElectroCo rejected the payment"

            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.FAILED,
                message=message,
            )

        return PaymentSubmissionResult(
            payment_reference=payment.payment_reference,
            status=BillerPaymentStatus.UNKNOWN,
            message=f"Unexpected ElectroCo response: {response.status_code}",
        )

    # --------------------------------------------------
    # Payment Status Inquiry
    # --------------------------------------------------

    async def check_payment_status(
        self,
        payment_reference: str,
    ) -> PaymentSubmissionResult:
        """
        Retrieve the status of an existing ElectroCo payment.
        This method must never submit a new payment.
        """

        encoded_reference = quote(
            payment_reference,
            safe="",
        )

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
            ) as client:

                response = await client.get(
                    f"{self.base_url}/api/v1/payments/{encoded_reference}/status"
                )

        except httpx.TimeoutException:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="ElectroCo status inquiry timed out",
            )

        except httpx.RequestError as error:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"ElectroCo connection error: {error}",
            )

        if response.status_code == 404:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Payment not found at ElectroCo",
            )

        if response.status_code >= 500:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"ElectroCo server error: {response.status_code}",
            )

        if response.status_code >= 400:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"ElectroCo status inquiry failed: {response.status_code}",
            )

        try:
            data = response.json()

        except ValueError:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Invalid ElectroCo status response",
            )

        provider_status = str(
            data.get("status", "")
        ).upper()

        if provider_status in ("CONFIRMED", "COMPLETED", "SUCCESS"):
            status = BillerPaymentStatus.COMPLETED

        elif provider_status in ("FAILED", "REJECTED"):
            status = BillerPaymentStatus.FAILED

        else:
            status = BillerPaymentStatus.UNKNOWN

        return PaymentSubmissionResult(
            payment_reference=payment_reference,
            status=status,
            provider_reference=data.get("provider_reference"),
            message=data.get("message"),
        )
