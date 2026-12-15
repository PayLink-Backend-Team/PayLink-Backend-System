"""Unknown payments are re-queried by the reconciliation worker (1, 5, 15 minutes)."""

from datetime import timedelta

import pytest

from app.models import OutboxEvent, Payment
from app.modules.biller_integration.factory import BillerAdapterFactory
from app.modules.biller_integration.interfaces import BillerPaymentResult, BillerPaymentStatus
from app.modules.reconciliation.status_inquiry import StatusInquiryService


class SlowBiller:
    """Times out on submit; status answers are scripted by the test."""

    answer = BillerPaymentStatus.UNKNOWN
    inquiries = 0

    async def submit_payment(self, customer_reference, amount, payment_reference,
                             callback_url=None):
        return BillerPaymentResult(payment_reference, BillerPaymentStatus.UNKNOWN)

    async def get_payment_status(self, payment_reference):
        SlowBiller.inquiries += 1
        return BillerPaymentResult(payment_reference, SlowBiller.answer)


@pytest.fixture
def unknown_payment(client, monkeypatch):
    SlowBiller.answer = BillerPaymentStatus.UNKNOWN
    SlowBiller.inquiries = 0
    monkeypatch.setattr(BillerAdapterFactory, "create", lambda code: SlowBiller())
    account = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011230009",
            "phone_number": "+201001230009",
            "email": "inq@example.com",
        },
    ).json()
    client.post(
        f"/api/v1/wallets/{account['wallet']['id']}/top-up",
        json={"amount": "500.00", "transaction_reference": "TOP-INQ"},
    )
    biller = client.post(
        "/api/v1/admin/billers", json={"code": "ELECTROCO", "name": "ElectroCo"}
    ).json()
    service = client.post(
        "/api/v1/admin/services",
        json={"biller_id": biller["id"], "service_code": "INQ", "name": "S"},
    ).json()
    return client.post(
        "/api/v1/payments",
        json={
            "customer_id": account["id"],
            "biller_service_id": service["id"],
            "bill_reference": "100001",
            "bill_amount": "100.00",
        },
        headers={"Idempotency-Key": "inq"},
    ).json()


def _payment(db, payment_id):
    db.expire_all()
    return db.query(Payment).filter_by(id=payment_id).one()


def test_unknown_payment_queues_a_reconciliation_event(unknown_payment, db_session):
    assert unknown_payment["status"] == "UNKNOWN"
    events = db_session.query(OutboxEvent).filter_by(event_type="payment.unknown").all()
    assert [e.aggregate_id for e in events] == [unknown_payment["id"]]


def test_confirmed_inquiry_completes_the_payment(unknown_payment, db_session):
    SlowBiller.answer = BillerPaymentStatus.CONFIRMED
    StatusInquiryService(db_session).handle_unknown_event(unknown_payment["id"])
    assert _payment(db_session, unknown_payment["id"]).status == "COMPLETED"


def test_retry_schedule_stops_after_three_retries(unknown_payment, db_session):
    payment_id = unknown_payment["id"]
    service = StatusInquiryService(db_session)
    service.handle_unknown_event(payment_id)
    service.handle_unknown_event(payment_id)  # redelivered message is ignored
    assert SlowBiller.inquiries == 1

    for minutes in (1, 5, 15):
        last = _payment(db_session, payment_id).updated_at
        service.run_due_retries(now=last + timedelta(minutes=minutes, seconds=-1))
        before = SlowBiller.inquiries
        service.run_due_retries(now=last + timedelta(minutes=minutes))
        assert SlowBiller.inquiries == before + 1

    last = _payment(db_session, payment_id).updated_at
    service.run_due_retries(now=last + timedelta(days=1))
    assert SlowBiller.inquiries == 4
    assert _payment(db_session, payment_id).status == "UNKNOWN"
