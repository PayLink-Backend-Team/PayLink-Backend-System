from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class BillerPaymentStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    ACCEPTED = "ACCEPTED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class BillInquiryResult:
    amount_due: Decimal
    currency: str
    status: str


@dataclass(frozen=True)
class BillerPaymentResult:
    payment_reference: str
    status: BillerPaymentStatus
    provider_reference: str | None = None
    message: str = ""


class BillerAdapter(ABC):
    """
    Base interface shared by all biller integrations.
    """

    @abstractmethod
    async def submit_payment(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
        callback_url: str | None = None,
    ) -> BillerPaymentResult:
        ...

    @abstractmethod
    async def get_payment_status(
        self,
        payment_reference: str,
    ) -> BillerPaymentResult:
        ...


class BillInquiryAdapter(BillerAdapter):
    """
    Extended interface for billers that support bill inquiry.
    """

    @abstractmethod
    async def inquire_bill(
        self,
        customer_reference: str,
    ) -> BillInquiryResult:
        ...
