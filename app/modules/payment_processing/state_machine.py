from enum import Enum
from typing import Dict, Set


class PaymentStatus(str, Enum):
    INITIATED = "INITIATED"
    FUNDS_HELD = "FUNDS_HELD"
    SENT_TO_BILLER = "SENT_TO_BILLER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
    REFUNDED = "REFUNDED"
    REJECTED = "REJECTED"


class IllegalStateTransitionError(Exception):
    def __init__(self, from_status: PaymentStatus, to_status: PaymentStatus):
        super().__init__(f"Illegal transition from {from_status.value} to {to_status.value}")


VALID_TRANSITIONS: Dict[PaymentStatus, Set[PaymentStatus]] = {
    PaymentStatus.INITIATED: {PaymentStatus.FUNDS_HELD, PaymentStatus.REJECTED},
    PaymentStatus.FUNDS_HELD: {PaymentStatus.SENT_TO_BILLER},
    PaymentStatus.SENT_TO_BILLER: {
        PaymentStatus.COMPLETED,
        PaymentStatus.FAILED,
        PaymentStatus.UNKNOWN,
    },
    PaymentStatus.UNKNOWN: {PaymentStatus.COMPLETED, PaymentStatus.FAILED},
    PaymentStatus.FAILED: {PaymentStatus.REFUNDED},
    PaymentStatus.COMPLETED: set(),
    PaymentStatus.REJECTED: set(),
    PaymentStatus.REFUNDED: set(),
}


class PaymentStateMachine:
    def __init__(self, initial_status: PaymentStatus = PaymentStatus.INITIATED):
        self.current_status = initial_status

    def transition_to(self, target: PaymentStatus) -> PaymentStatus:
        if target not in VALID_TRANSITIONS.get(self.current_status, set()):
            raise IllegalStateTransitionError(self.current_status, target)
        self.current_status = target
        return self.current_status

    def approve_manual_refund(self) -> PaymentStatus:
        """
        Privileged FR-27 transition: allows support-approved refund strictly from COMPLETED.
        See Docs/STATE_MACHINE_REFUND_CONFLICT.md for specification conflict resolution.
        """
        if self.current_status != PaymentStatus.COMPLETED:
            raise IllegalStateTransitionError(self.current_status, PaymentStatus.REFUNDED)
        self.current_status = PaymentStatus.REFUNDED
        return self.current_status
