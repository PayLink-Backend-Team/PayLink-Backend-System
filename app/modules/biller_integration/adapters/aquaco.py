import xml.etree.ElementTree as ET
from decimal import Decimal

import httpx

from app.core.config import settings
from app.modules.biller_integration.interfaces import (
    BillerAdapter,
    BillerPaymentResult,
    BillerPaymentStatus,
    BillInquiryResult,
)

SOAP_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"


class AquaCoSOAPFault(Exception):
    """Raised when AquaCo returns a SOAP Fault."""


class AquaCoAdapter(BillerAdapter):

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
    ):
        self.base_url = (
            base_url or settings.AQUACO_BASE_URL
        ).rstrip("/")

        self.timeout = (
            timeout
            if timeout is not None
            else settings.BILLER_HTTP_TIMEOUT_SECONDS
        )

    def _build_soap_request(self, operation: str, fields: dict) -> str:
        envelope = ET.Element(
            f"{{{SOAP_NAMESPACE}}}Envelope"
        )

        body = ET.SubElement(
            envelope,
            f"{{{SOAP_NAMESPACE}}}Body",
        )

        operation_element = ET.SubElement(
            body,
            operation,
        )

        for field_name, value in fields.items():
            ET.SubElement(
                operation_element,
                field_name,
            ).text = str(value)

        return ET.tostring(
            envelope,
            encoding="unicode",
            xml_declaration=True,
        )

    def _find_element(self, root: ET.Element, tag_name: str):
        for element in root.iter():
            if element.tag.split("}")[-1] == tag_name:
                return element

        return None

    def _get_text(self, root: ET.Element, tag_name: str):
        element = self._find_element(root, tag_name)

        if element is None or element.text is None:
            return None

        return element.text.strip()

    def _parse_soap_response(self, content: bytes) -> ET.Element:
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise ValueError("Invalid SOAP XML response") from exc

        fault = self._find_element(root, "Fault")

        if fault is not None:
            message = self._get_text(fault, "faultstring")
            raise AquaCoSOAPFault(
                message or "AquaCo returned a SOAP Fault"
            )

        return root

    async def _send_soap(self, operation: str, fields: dict) -> ET.Element:

        xml_payload = self._build_soap_request(
            operation,
            fields,
        )

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
        ) as client:

            response = await client.post(
                "/soap",
                content=xml_payload,
                headers={
                    "Content-Type": "text/xml; charset=utf-8"
                },
            )

            root = self._parse_soap_response(response.content)

            response.raise_for_status()

            return root

    async def inquire_bill(
        self,
        customer_reference: str,
    ) -> BillInquiryResult:

        root = await self._send_soap(
            operation="GetBill",
            fields={
                "AccountNumber": customer_reference,
            },
        )

        amount_due = self._get_text(root, "AmountDue")
        currency = self._get_text(root, "Currency")
        status = self._get_text(root, "Status")

        if not amount_due or not currency or not status:
            raise ValueError("Incomplete AquaCo bill response")

        return BillInquiryResult(
            amount_due=Decimal(amount_due),
            currency=currency,
            status=status,
        )

    async def submit_payment(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
        callback_url: str | None = None,
    ) -> BillerPaymentResult:

        try:
            root = await self._send_soap(
                operation="PayBill",
                fields={
                    "AccountNumber": customer_reference,
                    "Amount": str(amount),
                    "PaymentReference": payment_reference,
                },
            )

            provider_reference = self._get_text(
                root,
                "ProviderReference",
            )

            provider_status = self._get_text(
                root,
                "Status",
            )

            message = self._get_text(
                root,
                "Message",
            ) or "AquaCo payment response received"

            if provider_status == "CONFIRMED":
                result_status = BillerPaymentStatus.CONFIRMED
            elif provider_status == "FAILED":
                result_status = BillerPaymentStatus.FAILED
            else:
                result_status = BillerPaymentStatus.UNKNOWN

            return BillerPaymentResult(
                payment_reference=payment_reference,
                provider_reference=provider_reference,
                status=result_status,
                message=message,
            )

        except AquaCoSOAPFault as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.FAILED,
                message=str(exc),
            )

        except httpx.TimeoutException:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message="AquaCo request timed out; payment status is unknown.",
            )

        except httpx.RequestError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"AquaCo connection error: {exc}",
            )

        except httpx.HTTPStatusError as exc:
            result_status = (
                BillerPaymentStatus.UNKNOWN
                if exc.response.status_code >= 500
                else BillerPaymentStatus.FAILED
            )

            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=result_status,
                message=f"AquaCo returned HTTP {exc.response.status_code}.",
            )

        except ValueError as exc:
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=str(exc),
            )

    async def get_payment_status(
        self,
        payment_reference: str,
    ) -> BillerPaymentResult:

        try:
            root = await self._send_soap(
                operation="GetPaymentStatus",
                fields={
                    "PaymentReference": payment_reference,
                },
            )

            provider_reference = self._get_text(
                root,
                "ProviderReference",
            )

            provider_status = self._get_text(
                root,
                "Status",
            )

            message = self._get_text(
                root,
                "Message",
            ) or "AquaCo payment status retrieved"

            if provider_status == "CONFIRMED":
                result_status = BillerPaymentStatus.CONFIRMED
            elif provider_status == "FAILED":
                result_status = BillerPaymentStatus.FAILED
            else:
                result_status = BillerPaymentStatus.UNKNOWN

            return BillerPaymentResult(
                payment_reference=payment_reference,
                provider_reference=provider_reference,
                status=result_status,
                message=message,
            )

        except (
            AquaCoSOAPFault,
            httpx.HTTPError,
            ValueError,
        ) as exc:

            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"Could not determine AquaCo payment status: {exc}",
            )
