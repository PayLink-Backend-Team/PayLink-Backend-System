import asyncio
import random
import xml.etree.ElementTree as ET

from decimal import Decimal, InvalidOperation

from fastapi import FastAPI, Request
from fastapi.responses import Response


app = FastAPI(
    title="AquaCo SOAP Mock Service",
    description="Mock SOAP service simulating AquaCo billing operations",
    version="1.1.0",
)


# Simulated bills
BILLS = {
    "200001": {
        "amount_due": Decimal("350.00"),
        "currency": "EGP",
        "status": "UNPAID",
    },
    "200002": {
        "amount_due": Decimal("600.00"),
        "currency": "EGP",
        "status": "UNPAID",
    },
}


# Store submitted payments by their unique payment reference.
# In-memory storage is used for this mock server.
PAYMENTS: dict[str, dict] = {}


# SOAP Namespace
SOAP_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"

ET.register_namespace("soap", SOAP_NAMESPACE)


# Create SOAP Response
def create_soap_response(body_content: ET.Element) -> str:
    envelope = ET.Element(
        f"{{{SOAP_NAMESPACE}}}Envelope"
    )

    body = ET.SubElement(
        envelope,
        f"{{{SOAP_NAMESPACE}}}Body"
    )

    body.append(body_content)

    return ET.tostring(
        envelope,
        encoding="unicode",
        xml_declaration=True,
    )


# Create SOAP Fault
def create_soap_fault(message: str) -> str:
    fault = ET.Element(
        f"{{{SOAP_NAMESPACE}}}Fault"
    )

    ET.SubElement(
        fault,
        "faultcode",
    ).text = "soap:Server"

    ET.SubElement(
        fault,
        "faultstring",
    ).text = message

    return create_soap_response(fault)


# Find XML Element by Tag Name
def find_element(parent: ET.Element, tag_name: str):
    for element in parent.iter():
        if element.tag.split("}")[-1] == tag_name:
            return element

    return None


# Get XML Element Text
def get_element_text(parent: ET.Element, tag_name: str):
    element = find_element(parent, tag_name)

    if element is None or element.text is None:
        return None

    return element.text.strip()


# Health Check
@app.get("/health")
def health_check():
    return {"status": "healthy"}


# SOAP Endpoint
@app.post("/soap")
async def soap_endpoint(request: Request):

    # Read incoming XML
    xml_data = await request.body()

    # Parse XML
    try:
        root = ET.fromstring(xml_data)

    except ET.ParseError:
        return Response(
            content=create_soap_fault("Invalid XML request"),
            media_type="text/xml",
            status_code=400,
        )

    # Validate SOAP Envelope
    if root.tag != f"{{{SOAP_NAMESPACE}}}Envelope":
        return Response(
            content=create_soap_fault("Invalid SOAP Envelope"),
            media_type="text/xml",
            status_code=400,
        )

    # Find SOAP Body
    soap_body = root.find(
        f"{{{SOAP_NAMESPACE}}}Body"
    )

    if soap_body is None or len(soap_body) == 0:
        return Response(
            content=create_soap_fault("Invalid SOAP Body"),
            media_type="text/xml",
            status_code=400,
        )

    # Identify requested operation
    operation = soap_body[0]
    operation_name = operation.tag.split("}")[-1]

    # Simulate AquaCo response delay
    await asyncio.sleep(random.uniform(2, 4))

    # --------------------------------------------------
    # GetBill: Bill Inquiry
    # --------------------------------------------------
    if operation_name == "GetBill":

        account_number = get_element_text(
            operation,
            "AccountNumber",
        )

        if not account_number:
            result = create_soap_fault(
                "Account number is required"
            )

        else:
            bill = BILLS.get(account_number)

            if bill is None:
                result = create_soap_fault(
                    "Bill not found"
                )

            else:
                response_body = ET.Element(
                    "GetBillResponse"
                )

                ET.SubElement(
                    response_body,
                    "AccountNumber",
                ).text = account_number

                ET.SubElement(
                    response_body,
                    "AmountDue",
                ).text = str(bill["amount_due"])

                ET.SubElement(
                    response_body,
                    "Currency",
                ).text = bill["currency"]

                ET.SubElement(
                    response_body,
                    "Status",
                ).text = bill["status"]

                result = create_soap_response(
                    response_body
                )

        return Response(
            content=result,
            media_type="text/xml",
        )

    # --------------------------------------------------
    # PayBill: Payment Submission
    # --------------------------------------------------
    elif operation_name == "PayBill":

        account_number = get_element_text(
            operation,
            "AccountNumber",
        )

        amount_text = get_element_text(
            operation,
            "Amount",
        )

        payment_reference = get_element_text(
            operation,
            "PaymentReference",
        )

        if not account_number or not amount_text or not payment_reference:
            result = create_soap_fault(
                "Missing required payment information"
            )

        else:

            # Check whether this payment reference was
            # already processed.
            existing_payment = PAYMENTS.get(payment_reference)

            if existing_payment:

                if (
                    existing_payment["account_number"] != account_number
                    or existing_payment["amount"] != amount_text
                ):
                    result = create_soap_fault(
                        "Payment reference already used with different data"
                    )

                else:
                    response_body = ET.Element(
                        "PayBillResponse"
                    )

                    ET.SubElement(
                        response_body,
                        "AccountNumber",
                    ).text = existing_payment["account_number"]

                    ET.SubElement(
                        response_body,
                        "PaymentReference",
                    ).text = payment_reference

                    ET.SubElement(
                        response_body,
                        "ProviderReference",
                    ).text = existing_payment["provider_reference"]

                    ET.SubElement(
                        response_body,
                        "Amount",
                    ).text = existing_payment["amount"]

                    ET.SubElement(
                        response_body,
                        "Currency",
                    ).text = existing_payment["currency"]

                    ET.SubElement(
                        response_body,
                        "Status",
                    ).text = existing_payment["status"]

                    result = create_soap_response(
                        response_body
                    )

            else:

                try:
                    amount = Decimal(amount_text)

                    if not amount.is_finite() or amount <= 0:
                        raise ValueError

                except (InvalidOperation, ValueError):

                    result = create_soap_fault(
                        "Invalid payment amount"
                    )

                else:

                    bill = BILLS.get(account_number)

                    if bill is None:

                        result = create_soap_fault(
                            "Bill not found"
                        )

                    elif bill["status"] == "PAID":

                        result = create_soap_fault(
                            "Bill has already been paid"
                        )

                    elif amount > bill["amount_due"]:

                        result = create_soap_fault(
                            "Payment amount exceeds bill amount"
                        )

                    else:

                        provider_reference = (
                            f"AQUA-{payment_reference}"
                        )

                        payment_record = {
                            "account_number": account_number,
                            "amount": str(amount),
                            "currency": bill["currency"],
                            "status": "CONFIRMED",
                            "provider_reference": provider_reference,
                            "message": "Payment confirmed successfully",
                        }

                        # Save payment before returning the response.
                        PAYMENTS[payment_reference] = payment_record

                        bill["status"] = "PAID"

                        response_body = ET.Element(
                            "PayBillResponse"
                        )

                        ET.SubElement(
                            response_body,
                            "AccountNumber",
                        ).text = account_number

                        ET.SubElement(
                            response_body,
                            "PaymentReference",
                        ).text = payment_reference

                        ET.SubElement(
                            response_body,
                            "ProviderReference",
                        ).text = provider_reference

                        ET.SubElement(
                            response_body,
                            "Amount",
                        ).text = str(amount)

                        ET.SubElement(
                            response_body,
                            "Currency",
                        ).text = bill["currency"]

                        ET.SubElement(
                            response_body,
                            "Status",
                        ).text = "CONFIRMED"

                        result = create_soap_response(
                            response_body
                        )

        return Response(
            content=result,
            media_type="text/xml",
        )

    # --------------------------------------------------
    # GetPaymentStatus: Payment Status Inquiry
    # --------------------------------------------------
    elif operation_name == "GetPaymentStatus":

        payment_reference = get_element_text(
            operation,
            "PaymentReference",
        )

        if not payment_reference:

            result = create_soap_fault(
                "Payment reference is required"
            )

        else:

            payment = PAYMENTS.get(payment_reference)

            if payment is None:

                result = create_soap_fault(
                    "Payment not found"
                )

            else:

                response_body = ET.Element(
                    "GetPaymentStatusResponse"
                )

                ET.SubElement(
                    response_body,
                    "PaymentReference",
                ).text = payment_reference

                ET.SubElement(
                    response_body,
                    "ProviderReference",
                ).text = payment["provider_reference"]

                ET.SubElement(
                    response_body,
                    "Status",
                ).text = payment["status"]

                ET.SubElement(
                    response_body,
                    "Message",
                ).text = payment["message"]

                result = create_soap_response(
                    response_body
                )

        return Response(
            content=result,
            media_type="text/xml",
        )

    # --------------------------------------------------
    # Unsupported Operation
    # --------------------------------------------------
    else:

        return Response(
            content=create_soap_fault(
                "Unsupported SOAP operation"
            ),
            media_type="text/xml",
            status_code=400,
        )