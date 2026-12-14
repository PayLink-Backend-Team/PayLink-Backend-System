import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone

import pika

from app.core.database import SessionLocal
from app.models import Account, Notification, OutboxEvent, Payment

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("paylink.worker")
EXCHANGE = "paylink.events"
ROUTES = {
    "payment.completed": "paylink.notifications",
    "payment.failed": "paylink.notifications",
    "payment.unknown": "paylink.reconciliation",
}


def rabbit_connection():
    credentials = pika.PlainCredentials(os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"])
    parameters = pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "rabbitmq"),
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        credentials=credentials,
        heartbeat=30,
        blocked_connection_timeout=30,
    )
    return pika.BlockingConnection(parameters)


def ensure_topology(channel):
    # Declare durable routing so queued work survives a broker restart.
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    for queue, routing_key in (
        ("paylink.notifications", "payment.completed"),
        ("paylink.notifications", "payment.failed"),
        ("paylink.reconciliation", "payment.unknown"),
    ):
        channel.queue_declare(queue=queue, durable=True)
        channel.queue_bind(exchange=EXCHANGE, queue=queue, routing_key=routing_key)
    channel.confirm_delivery()


def publish_outbox(channel):
    # Publish committed outbox rows and mark them only after RabbitMQ confirms receipt.
    db = SessionLocal()
    try:
        events = (
            db.query(OutboxEvent)
            .filter(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .limit(100)
            .all()
        )
        for event in events:
            route = ROUTES.get(event.event_type)
            if not route:
                logger.error("No RabbitMQ route configured for event %s", event.event_type)
                continue
            channel.basic_publish(
                exchange=EXCHANGE,
                routing_key=event.event_type,
                body=event.payload_json,
                properties=pika.BasicProperties(
                    delivery_mode=2,
                    content_type="application/json",
                    message_id=event.id,
                ),
                mandatory=True,
            )
            # Confirm mode raises for a nack or unroutable message; successful calls may return None.
            event.published_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
    finally:
        db.close()


def handle_notification(channel, method, properties, body):
    # Record delivery intent once; provider adapters can deliver and retry these rows later.
    try:
        payload = json.loads(body)
        db = SessionLocal()
        try:
            payment = db.query(Payment).filter(Payment.id == payload["payment_id"]).first()
            if payment:
                account = db.query(Account).filter(Account.id == payment.customer_id).first()
                if account and account.phone_number:
                    for delivery_channel in ("SMS", "PUSH"):
                        notification_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{payment.id}:{delivery_channel}"))
                        exists = db.query(Notification).filter(Notification.id == notification_id).first()
                        if not exists:
                            db.add(Notification(
                                id=notification_id,
                                payment_id=payment.id,
                                recipient_phone=account.phone_number,
                                channel=delivery_channel,
                                template_code=payment.status,
                                message_body=payload.get("message", f"Payment {payment.id} is {payment.status}."),
                                status="PENDING",
                            ))
                    db.commit()
            channel.basic_ack(delivery_tag=method.delivery_tag)
        finally:
            db.close()
    except Exception:
        logger.exception("Notification event failed; broker will redeliver it")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)


def run():
    while True:
        try:
            connection = rabbit_connection()
            channel = connection.channel()
            ensure_topology(channel)
            channel.basic_qos(prefetch_count=10)
            channel.basic_consume("paylink.notifications", handle_notification)
            while connection.is_open:
                publish_outbox(channel)
                connection.process_data_events(time_limit=1)
        except Exception:
            logger.exception("Worker connection failed; retrying shortly")
            time.sleep(5)


if __name__ == "__main__":
    run()
