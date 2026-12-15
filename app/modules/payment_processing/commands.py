"""Command objects for payment-related biller operations."""

import asyncio
from dataclasses import dataclass

from app.modules.biller_integration.interfaces import BillerAdapter, BillerPaymentResult


@dataclass(frozen=True)
class RetryPaymentCommand:
    """Encapsulates one status inquiry for an uncertain payment.

    Despite the historical class name in the design model, this command only
    queries the biller's existing payment status. It never resubmits a payment.
    """

    payment_id: str
    adapter: BillerAdapter

    def execute(self) -> BillerPaymentResult:
        return asyncio.run(self.adapter.get_payment_status(self.payment_id))
