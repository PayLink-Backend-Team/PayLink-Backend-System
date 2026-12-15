"""Tests for the Observer and Command patterns used by payment processing."""

import json
from types import SimpleNamespace

from app.modules.biller_integration.interfaces import BillerPaymentResult, BillerPaymentStatus
from app.modules.payment_processing.commands import RetryPaymentCommand
from app.modules.payment_processing.observers import (
    OutboxEventObserver,
    PaymentEventSubject,
    PaymentObserver,
)
from app.modules.payment_processing.settlement import record_event


class RecordingObserver(PaymentObserver):
    def __init__(self):
        self.events = []

    def on_payment_state_changed(self, db, payment, event_type, message=""):
        self.events.append((payment.id, event_type, message))


class RecordingSession:
    def __init__(self):
        self.added = []

    def add(self, item):
        self.added.append(item)


def test_payment_event_subject_notifies_attached_observers():
    observer = RecordingObserver()
    subject = PaymentEventSubject()
    payment = SimpleNamespace(id="payment-1", status="COMPLETED")

    subject.attach(observer)
    subject.notify(None, payment, "payment.completed", "Payment completed")
    subject.detach(observer)
    subject.notify(None, payment, "payment.failed", "Ignored after detach")

    assert observer.events == [
        ("payment-1", "payment.completed", "Payment completed")
    ]


def test_record_event_persists_through_the_transactional_outbox_observer():
    db = RecordingSession()
    payment = SimpleNamespace(id="payment-2", status="COMPLETED")

    record_event(db, payment, "payment.completed", "Payment completed")

    assert len(db.added) == 1
    outbox_event = db.added[0]
    assert outbox_event.aggregate_id == payment.id
    assert outbox_event.event_type == "payment.completed"
    assert json.loads(outbox_event.payload_json) == {
        "payment_id": payment.id,
        "status": "COMPLETED",
        "message": "Payment completed",
    }


def test_retry_payment_command_queries_status_without_resubmitting():
    class FakeBillerAdapter:
        def __init__(self):
            self.status_inquiries = 0
            self.payment_submissions = 0

        async def get_payment_status(self, payment_reference):
            self.status_inquiries += 1
            return BillerPaymentResult(
                payment_reference=payment_reference,
                status=BillerPaymentStatus.CONFIRMED,
            )

        async def submit_payment(self, *args, **kwargs):
            self.payment_submissions += 1
            raise AssertionError("A status retry must not resubmit the payment")

    adapter = FakeBillerAdapter()
    result = RetryPaymentCommand("payment-3", adapter).execute()

    assert result.status == BillerPaymentStatus.CONFIRMED
    assert adapter.status_inquiries == 1
    assert adapter.payment_submissions == 0
