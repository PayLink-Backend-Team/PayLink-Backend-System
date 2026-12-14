import json
import os
import time
import uuid
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import (
    Account,
    Biller,
    BillerService,
    Notification,
    OutboxEvent,
    Payment,
)


@pytest.mark.integration
def test_outbox_event_is_published_and_processed_by_worker(db_session, monkeypatch):
    """Exercise SQL outbox, RabbitMQ delivery, and the real notification handler."""
    if not os.getenv("RABBITMQ_HOST"):
        pytest.skip("Set RABBITMQ_HOST to run the RabbitMQ integration test")

    pytest.importorskip("pika")
    from app.workers import event_worker

    account = Account(phone_number=f"+2010{uuid.uuid4().int % 10**8:08d}", role="CUSTOMER")
    biller = Biller(code=f"TEST-{uuid.uuid4().hex[:8]}", name="Test Biller", protocol="REST")
    db_session.add_all([account, biller])
    db_session.flush()
    service = BillerService(
        biller_id=biller.id,
        service_code=f"TEST-{uuid.uuid4().hex[:8]}",
        name="Test Service",
    )
    db_session.add(service)
    db_session.flush()

    payment = Payment(
        idempotency_key=f"rabbit-test-{uuid.uuid4()}",
        customer_id=account.id,
        biller_service_id=service.id,
        bill_reference="TEST-REF",
        bill_amount=Decimal("10.00"),
        fee_amount=Decimal("0.00"),
        agent_commission=Decimal("0.00"),
        total_amount=Decimal("10.00"),
        status="COMPLETED",
    )
    db_session.add(payment)
    db_session.flush()
    event = OutboxEvent(
        aggregate_id=payment.id,
        event_type="payment.completed",
        payload_json=json.dumps({"payment_id": payment.id, "status": "COMPLETED"}),
    )
    db_session.add(event)
    db_session.commit()

    # Point the real publisher and consumer handler at this test's isolated SQL database.
    test_sessions = sessionmaker(bind=db_session.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(event_worker, "SessionLocal", test_sessions)

    connection = event_worker.rabbit_connection()
    publisher_channel = connection.channel()
    event_worker.ensure_topology(publisher_channel)
    test_queue = f"paylink.integration.{uuid.uuid4()}"
    publisher_channel.queue_declare(queue=test_queue, exclusive=True, auto_delete=True)
    publisher_channel.queue_bind(
        exchange=event_worker.EXCHANGE,
        queue=test_queue,
        routing_key="payment.completed",
    )

    try:
        event_worker.publish_outbox(publisher_channel)
        db_session.expire_all()
        stored_event = db_session.query(OutboxEvent).filter_by(id=event.id).one()
        assert stored_event.published_at is not None

        consumer_channel = connection.channel()
        deadline = time.monotonic() + 10
        message = None
        while time.monotonic() < deadline:
            message = consumer_channel.basic_get(queue=test_queue, auto_ack=False)
            if message[0] is not None:
                break
            time.sleep(0.1)
        assert message is not None and message[0] is not None, "RabbitMQ did not deliver the event"

        method, properties, body = message
        assert properties.message_id == event.id
        event_worker.handle_notification(consumer_channel, method, properties, body)

        db_session.expire_all()
        notifications = (
            db_session.query(Notification).filter_by(payment_id=payment.id).all()
        )
        assert {notification.channel for notification in notifications} == {"SMS", "PUSH"}
        assert all(notification.status == "PENDING" for notification in notifications)
    finally:
        publisher_channel.queue_delete(queue=test_queue)
        connection.close()
