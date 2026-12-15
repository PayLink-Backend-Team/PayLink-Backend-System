"""Hard Case 5: the SMS provider is down when a payment completes."""

from decimal import Decimal

from app.models import Notification, Payment
from app.modules.notifications.provider import NotificationProvider, ProviderUnavailableError
from app.modules.notifications.service import NotificationDeliveryService


class SmsDownProvider(NotificationProvider):
    def __init__(self):
        self.attempts = {"SMS": 0, "PUSH": 0}

    def send(self, channel, recipient, message):
        self.attempts[channel] += 1
        if channel == "SMS":
            raise ProviderUnavailableError("SMS provider is down")


def _completed_payment(client):
    account = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011230005",
            "phone_number": "+201001230005",
            "email": "hc5@example.com",
        },
    ).json()
    client.post(
        f"/api/v1/wallets/{account['wallet']['id']}/top-up",
        json={"amount": "500.00", "transaction_reference": "TOP-HC5"},
    )
    biller = client.post(
        "/api/v1/admin/billers", json={"code": "ELECTROCO", "name": "ElectroCo"}
    ).json()
    service = client.post(
        "/api/v1/admin/services",
        json={"biller_id": biller["id"], "service_code": "HC5", "name": "S"},
    ).json()
    return client.post(
        "/api/v1/payments",
        json={
            "customer_id": account["id"],
            "biller_service_id": service["id"],
            "bill_reference": "100001",
            "bill_amount": "100.00",
        },
        headers={"Idempotency-Key": "hc5"},
    ).json()


def test_hard_case_5_sms_down_payment_completes_and_sms_is_marked_undelivered(
    client, db_session
):
    payment = _completed_payment(client)
    assert payment["status"] == "COMPLETED"
    for channel in ("SMS", "PUSH"):
        db_session.add(
            Notification(
                payment_id=payment["id"],
                recipient_phone="+201001230005",
                channel=channel,
                message_body="Payment completed.",
            )
        )
    db_session.commit()

    provider = SmsDownProvider()
    service = NotificationDeliveryService(db_session, provider)
    for _ in range(6):
        service.deliver_pending()

    db_session.expire_all()
    rows = {n.channel: n for n in db_session.query(Notification).all()}
    assert rows["SMS"].status == "UNDELIVERED"
    assert rows["SMS"].retry_count == 3
    assert rows["PUSH"].status == "SENT"
    # One first attempt plus exactly three retries.
    assert provider.attempts == {"SMS": 4, "PUSH": 1}
    stored = db_session.query(Payment).filter_by(id=payment["id"]).one()
    assert stored.status == "COMPLETED"
    assert stored.total_amount == Decimal("102.50")
