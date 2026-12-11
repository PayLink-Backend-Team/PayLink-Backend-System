
import xml.etree.ElementTree as ET

import httpx

from app.modules.biller_integration.adapters.base import (
    BaseBillerAdapter,
    BaseBillInquiryAdapter,
)

from app.modules.biller_integration.schemas import (
    PaymentSubmission,
    PaymentSubmissionResult,
    BillerPaymentStatus,
    BillInquiryRequest,
    BillInquiryResult,
)


SOAP_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"

ET.register_namespace("soap", SOAP_NAMESPACE)


class AquaCoAdapter(BaseBillerAdapter, BaseBillInquiryAdapter):
    """
    Adapter responsible for communicating with AquaCo SOAP API.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8002",
        timeout: float = 10.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _build_soap_request(
        self,
        operation_name: str,
        fields: dict,
    ) -> bytes:

        envelope = ET.Element(
            f"{{{SOAP_NAMESPACE}}}Envelope"
        )

        body = ET.SubElement(
            envelope,
            f"{{{SOAP_NAMESPACE}}}Body"
        )

        operation = ET.SubElement(
            body,
            operation_name,
        )

        for field_name, value in fields.items():
            ET.SubElement(
                operation,
                field_name,
            ).text = str(value)

        return ET.tostring(
            envelope,
            encoding="utf-8",
            xml_declaration=True,
        )

    def _parse_soap_response(
        self,
        response_content: bytes,
    ) -> ET.Element:

        root = ET.fromstring(response_content)

        if root.tag != f"{{{SOAP_NAMESPACE}}}Envelope":
            raise ValueError("Invalid SOAP Envelope")

        body = root.find(
            f"{{{SOAP_NAMESPACE}}}Body"
        )

        if body is None or len(body) == 0:
            raise ValueError("Invalid SOAP Body")

        return body[0]

    @staticmethod
    def _find_element(
        parent: ET.Element,
        tag_name: str,
    ):

        for element in parent.iter():
            if element.tag.split("}")[-1] == tag_name:
                return element

        return None

    def _get_element_text(
        self,
        parent: ET.Element,
        tag_name: str,
    ):

        element = self._find_element(
            parent,
            tag_name,
        )

        if element is None or element.text is None:
            return None

        return element.text.strip()

    def _get_fault_message(
        self,
        operation: ET.Element,
    ):

        fault = self._find_element(
            operation,
            "Fault",
        )

        if fault is None:
            return None

        return (
            self._get_element_text(
                fault,
                "faultstring",
            )
            or "AquaCo rejected the request"
        )

    async def _send_soap_request(
        self,
        operation_name: str,
        fields: dict,
    ) -> ET.Element:

        xml_request = self._build_soap_request(
            operation_name,
            fields,
        )

        async with httpx.AsyncClient(
            timeout=self.timeout,
        ) as client:

            response = await client.post(
                f"{self.base_url}/soap",
                content=xml_request,
                headers={
                    "Content-Type": "text/xml; charset=utf-8",
                },
            )

        response.raise_for_status()

        return self._parse_soap_response(
            response.content
        )

    # Bill Inquiry
    async def inquire_bill(
        self,
        request: BillInquiryRequest,
    ) -> BillInquiryResult:

        operation = await self._send_soap_request(
            "GetBill",
            {
                "AccountNumber": request.customer_reference,
            },
        )

        fault_message = self._get_fault_message(operation)

        if fault_message:
            raise ValueError(
                f"AquaCo inquiry failed: {fault_message}"
            )

        return BillInquiryResult(
            customer_reference=self._get_element_text(
                operation,
                "AccountNumber",
            ),
            amount_due=self._get_element_text(
                operation,
                "AmountDue",
            ),
            currency=self._get_element_text(
                operation,
                "Currency",
            ),
            status=self._get_element_text(
                operation,
                "Status",
            ),
        )

    # Payment Submission
    async def submit_payment(
        self,
        payment: PaymentSubmission,
    ) -> PaymentSubmissionResult:

        try:
            operation = await self._send_soap_request(
                "PayBill",
                {
                    "AccountNumber": payment.customer_reference,
                    "Amount": payment.amount,
                    "PaymentReference": payment.payment_reference,
                },
            )

        except httpx.TimeoutException:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="AquaCo request timed out",
            )

        except httpx.RequestError as error:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"AquaCo connection error: {error}",
            )

        except httpx.HTTPStatusError as error:
            if error.response.status_code >= 500:
                return PaymentSubmissionResult(
                    payment_reference=payment.payment_reference,
                    status=BillerPaymentStatus.UNKNOWN,
                    message="Unexpected AquaCo server error",
                )

            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.FAILED,
                message=f"AquaCo HTTP error: {error.response.status_code}",
            )

        except (ET.ParseError, ValueError):
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Invalid SOAP response from AquaCo",
            )

        fault_message = self._get_fault_message(operation)

        if fault_message:
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.FAILED,
                message=fault_message,
            )

        payment_status = self._get_element_text(
            operation,
            "Status",
        )

        provider_reference = self._get_element_text(
            operation,
            "ProviderReference",
        )

        if payment_status == "CONFIRMED":
            return PaymentSubmissionResult(
                payment_reference=payment.payment_reference,
                status=BillerPaymentStatus.COMPLETED,
                provider_reference=provider_reference,
                message="Payment confirmed successfully",
            )

        return PaymentSubmissionResult(
            payment_reference=payment.payment_reference,
            status=BillerPaymentStatus.UNKNOWN,
            message="Unexpected payment response from AquaCo",
        )

    # Payment Status Inquiry
    async def check_payment_status(
        self,
        payment_reference: str,
    ) -> PaymentSubmissionResult:

        try:
            operation = await self._send_soap_request(
                "GetPaymentStatus",
                {
                    "PaymentReference": payment_reference,
                },
            )

        except httpx.TimeoutException:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="AquaCo status inquiry timed out",
            )

        except httpx.RequestError as error:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"AquaCo connection error: {error}",
            )

        except httpx.HTTPStatusError as error:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"AquaCo status inquiry HTTP error: {error.response.status_code}",
            )

        except (ET.ParseError, ValueError):
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="Invalid SOAP status response from AquaCo",
            )

        fault_message = self._get_fault_message(operation)

        if fault_message:
            return PaymentSubmissionResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=fault_message,
            )

        payment_status = self._get_element_text(
            operation,
            "Status",
        )

        provider_reference = self._get_element_text(
            operation,
            "ProviderReference",
        )

        message = self._get_element_text(
            operation,
            "Message",
        )

        if payment_status == "CONFIRMED":
            status = BillerPaymentStatus.COMPLETED

        elif payment_status == "FAILED":
            status = BillerPaymentStatus.FAILED

        else:
            status = BillerPaymentStatus.UNKNOWN

        return PaymentSubmissionResult(
            payment_reference=payment_reference,
            status=status,
            provider_reference=provider_reference,
            message=message or "AquaCo payment status retrieved",
        )
