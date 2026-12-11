from abc import ABC, abstractmethod

from app.modules.biller_integration.schemas import (
    BillInquiryRequest,
    BillInquiryResult,
    PaymentSubmission,
    PaymentSubmissionResult,
)


class BaseBillerAdapter(ABC):
    """
    Base interface for all Biller Payment Adapters.
    """

    @abstractmethod
    async def submit_payment(
        self,
        payment: PaymentSubmission,
    ) -> PaymentSubmissionResult:
        """Submit a new payment request to the biller."""
        raise NotImplementedError

    async def check_payment_status(
        self,
        payment_reference: str,
    ) -> PaymentSubmissionResult:
        """
        Check the status of an existing payment.
        Must never submit a new payment.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} does not implement payment status inquiry"
        )


class BaseBillInquiryAdapter(ABC):
    """
    Interface for Billers that support bill inquiry.
    """

    @abstractmethod
    async def inquire_bill(
        self,
        request: BillInquiryRequest,
    ) -> BillInquiryResult:
        """Retrieve bill information from the biller."""
        raise NotImplementedError
