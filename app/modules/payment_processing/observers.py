"""Observer-based dispatch for payment lifecycle events.

The outbox observer writes to the caller's SQLAlchemy session. The event row is
therefore committed or rolled back with the payment transaction.
"""

import json
from abc import ABC, abstractmethod

from sqlalchemy.orm import Session

from app.models import OutboxEvent, Payment


class PaymentObserver(ABC):
    """Interface for components interested in payment lifecycle events."""

    @abstractmethod
    def on_payment_state_changed(
        self,
        db: Session,
        payment: Payment,
        event_type: str,
        message: str = "",
    ) -> None:
        """Handle a payment event using the caller's active transaction."""


class OutboxEventObserver(PaymentObserver):
    """Persists a domain event to the transactional outbox."""

    def on_payment_state_changed(
        self,
        db: Session,
        payment: Payment,
        event_type: str,
        message: str = "",
    ) -> None:
        payload = {"payment_id": payment.id, "status": payment.status}
        if message:
            payload["message"] = message
        db.add(
            OutboxEvent(
                aggregate_id=payment.id,
                event_type=event_type,
                payload_json=json.dumps(payload),
            )
        )


class PaymentEventSubject:
    """Maintains observers and notifies them when a payment event is recorded."""

    def __init__(self, observers: tuple[PaymentObserver, ...] = ()):
        self._observers = list(observers)

    def attach(self, observer: PaymentObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: PaymentObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(
        self,
        db: Session,
        payment: Payment,
        event_type: str,
        message: str = "",
    ) -> None:
        for observer in tuple(self._observers):
            observer.on_payment_state_changed(db, payment, event_type, message)


payment_event_subject = PaymentEventSubject((OutboxEventObserver(),))
