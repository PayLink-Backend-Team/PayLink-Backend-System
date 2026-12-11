import asyncio
import json
import logging
import os

from datetime import datetime, timezone

import aio_pika
import httpx

from sqlalchemy.orm import sessionmaker

from app.core.database import engine
from app.models import Notification


# ==================================================
# Logging
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger("notification_worker")


# ==================================================
# Database
# ==================================================

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


# ==================================================
# RabbitMQ Configuration
# ==================================================

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))

RABBITMQ_USER = os.getenv("RABBITMQ_USER", "paylink")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD")
RABBITMQ_VHOST = os.getenv("RABBITMQ_VHOST", "/")

EXCHANGE_NAME = "paylink.events"

NOTIFICATIONS_QUEUE = "paylink.notifications"
UNDELIVERED_QUEUE = "paylink.notifications.undelivered"


# ==================================================
# Notification Configuration
# ==================================================

MAX_RETRIES = 3

# Initial attempt + 3 retries = 4 attempts.
RETRY_DELAYS = [2, 5, 10]

HTTP_TIMEOUT = 15.0

SMS_PROVIDER_URL = os.getenv("SMS_PROVIDER_URL")
SMS_PROVIDER_TOKEN = os.getenv("SMS_PROVIDER_TOKEN")

PUSH_PROVIDER_URL = os.getenv("PUSH_PROVIDER_URL")
PUSH_PROVIDER_TOKEN = os.getenv("PUSH_PROVIDER_TOKEN")


# ==================================================
# Database Helpers
# ==================================================

def get_notification(notification_id: str):
    """
    Retrieve notification information from SQL Server.
    """

    db = SessionLocal()

    try:

        notification = (
            db.query(Notification)
            .filter(
                Notification.id == notification_id
            )
            .first()
        )

        if not notification:
            return None

        return {
            "notification_id": notification.id,
            "payment_id": notification.payment_id,
            "channel": notification.channel.lower(),
            "recipient": notification.recipient_phone,
            "message": notification.message_body,
            "status": notification.status,
            "retry_count": notification.retry_count or 0,
        }

    finally:
        db.close()


def update_notification_status(
    notification_id: str,
    status: str,
    retry_count: int | None = None,
):
    """
    Update notification delivery status in SQL Server.
    """

    db = SessionLocal()

    try:

        notification = (
            db.query(Notification)
            .filter(
                Notification.id == notification_id
            )
            .first()
        )

        if not notification:
            raise ValueError(
                f"Notification not found: {notification_id}"
            )

        notification.status = status

        if retry_count is not None:
            notification.retry_count = retry_count

        db.commit()

        logger.info(
            "Notification database status updated. "
            "ID=%s Status=%s RetryCount=%s",
            notification_id,
            status,
            notification.retry_count,
        )

    except Exception:

        db.rollback()
        raise

    finally:
        db.close()


def record_failed_attempt(
    notification_id: str,
    retry_count: int,
):
    """
    Persist a failed delivery attempt.
    """

    db = SessionLocal()

    try:

        notification = (
            db.query(Notification)
            .filter(
                Notification.id == notification_id
            )
            .first()
        )

        if not notification:
            raise ValueError(
                f"Notification not found: {notification_id}"
            )

        notification.retry_count = retry_count
        notification.status = "PENDING"

        db.commit()

    except Exception:

        db.rollback()
        raise

    finally:
        db.close()


# ==================================================
# Send Notification
# ==================================================

async def send_notification(notification: dict) -> None:
    """
    Send SMS or Push notification through an external provider.
    """

    channel = notification.get("channel")
    recipient = notification.get("recipient")
    message = notification.get("message")

    notification_id = notification.get(
        "notification_id"
    )

    if not notification_id:
        raise ValueError(
            "Notification ID is required"
        )

    if not recipient or not message:
        raise ValueError(
            "Notification recipient and message are required"
        )

    # Select provider.
    if channel == "sms":

        provider_url = SMS_PROVIDER_URL
        provider_token = SMS_PROVIDER_TOKEN

    elif channel == "push":

        provider_url = PUSH_PROVIDER_URL
        provider_token = PUSH_PROVIDER_TOKEN

    else:

        raise ValueError(
            f"Unsupported notification channel: {channel}"
        )

    if not provider_url:

        raise RuntimeError(
            f"No provider URL configured for {channel}"
        )

    payload = {
        "notification_id": notification_id,
        "recipient": recipient,
        "message": message,
    }

    headers = {
        "Content-Type": "application/json",

        # Allows compatible providers to deduplicate
        # repeated delivery requests.
        "Idempotency-Key": notification_id,
    }

    if provider_token:

        headers["Authorization"] = (
            f"Bearer {provider_token}"
        )

    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT
    ) as client:

        response = await client.post(
            provider_url,
            json=payload,
            headers=headers,
        )

        response.raise_for_status()

    logger.info(
        "%s notification delivered to %s",
        channel.upper(),
        recipient,
    )


# ==================================================
# Publish Undelivered Event
# ==================================================

async def publish_undelivered_event(
    exchange,
    notification: dict,
    original_event_id: str,
    error_message: str,
):
    """
    Publish a durable NotificationUndelivered event.

    A deterministic event ID helps downstream consumers
    recognize duplicate publications.
    """

    notification_id = notification["notification_id"]

    event_id = f"notification-undelivered-{notification_id}"

    event_data = {
        "event_id": event_id,
        "event_type": "NotificationUndelivered",
        "occurred_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "payload": {
            "notification_id": notification_id,
            "payment_id": notification.get("payment_id"),
            "original_event_id": original_event_id,
            "channel": notification["channel"],
            "recipient": notification["recipient"],
            "status": "undelivered",
            "attempts": MAX_RETRIES + 1,
            "error": error_message,
        },
    }

    message = aio_pika.Message(
        body=json.dumps(
            event_data,
            ensure_ascii=False,
        ).encode("utf-8"),

        message_id=event_id,

        content_type="application/json",

        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,

        type="NotificationUndelivered",
    )

    await exchange.publish(
        message,
        routing_key="notification.undelivered",
        mandatory=True,
    )

    logger.error(
        "Notification undelivered event published. ID=%s",
        notification_id,
    )


# ==================================================
# Process Notification Message
# ==================================================

async def process_notification(
    incoming_message: aio_pika.IncomingMessage,
    exchange,
):
    """
    Consume one notification event.

    Attempts:
        1 initial attempt
        3 retries

    Total maximum attempts: 4.
    """

    # --------------------------------------------------
    # Step 1: Parse Event
    # --------------------------------------------------

    try:

        event = json.loads(
            incoming_message.body.decode("utf-8")
        )

        event_id = event.get("event_id")

        event_payload = event.get("payload", {})

        if not isinstance(event_payload, dict):
            raise ValueError(
                "Invalid event payload"
            )

        notification_payload = event_payload.get(
            "notification",
            event_payload,
        )

        if not isinstance(notification_payload, dict):
            raise ValueError(
                "Invalid notification payload"
            )

        notification_id = notification_payload.get(
            "notification_id"
        )

        if not notification_id:
            raise ValueError(
                "Notification ID is missing"
            )

    except (
        json.JSONDecodeError,
        UnicodeDecodeError,
        ValueError,
        AttributeError,
    ) as error:

        logger.error(
            "Invalid notification event: %s",
            error,
        )

        await incoming_message.reject(
            requeue=False
        )

        return

    # --------------------------------------------------
    # Step 2: Load Notification from SQL Server
    # --------------------------------------------------

    try:

        notification = get_notification(
            notification_id
        )

        if notification is None:

            logger.error(
                "Notification record not found: %s",
                notification_id,
            )

            await incoming_message.reject(
                requeue=False
            )

            return

        # --------------------------------------------------
        # Step 3: Check Current Status
        # --------------------------------------------------

        if notification["status"] in (
            "DELIVERED",
            "UNDELIVERED",
        ):

            logger.info(
                "Notification already processed. "
                "ID=%s Status=%s",
                notification_id,
                notification["status"],
            )

            await incoming_message.ack()

            return

        # Use the persisted Notification record
        # as the source of truth.
        retry_count = notification["retry_count"]

        last_error = "Previous delivery attempts failed"

        # --------------------------------------------------
        # Step 4: Check Whether Retries Were Exhausted
        # --------------------------------------------------

        if retry_count > MAX_RETRIES + 1:

            raise ValueError(
                "Invalid notification retry count"
            )

        if retry_count >= MAX_RETRIES + 1:

            await publish_undelivered_event(
                exchange=exchange,
                notification=notification,
                original_event_id=event_id,
                error_message=last_error,
            )

            update_notification_status(
                notification_id=notification_id,
                status="UNDELIVERED",
            )

            await incoming_message.ack()

            return

        # --------------------------------------------------
        # Step 5: Initial Attempt + Remaining Retries
        # --------------------------------------------------

        for attempt in range(
            retry_count + 1,
            MAX_RETRIES + 2,
        ):

            try:

                await send_notification(
                    notification
                )

                # Persist successful delivery.
                update_notification_status(
                    notification_id=notification_id,
                    status="DELIVERED",
                    retry_count=attempt - 1,
                )

                logger.info(
                    "Notification delivered successfully. "
                    "ID=%s Attempt=%s",
                    notification_id,
                    attempt,
                )

                await incoming_message.ack()

                return

            except Exception as error:

                last_error = str(error)

                logger.warning(
                    "Notification delivery failed. "
                    "ID=%s Attempt=%s/%s Error=%s",
                    notification_id,
                    attempt,
                    MAX_RETRIES + 1,
                    error,
                )

                # Save every failed attempt.
                record_failed_attempt(
                    notification_id=notification_id,
                    retry_count=attempt,
                )

                # Wait before the next retry.
                if attempt <= MAX_RETRIES:

                    delay = RETRY_DELAYS[attempt - 1]

                    logger.info(
                        "Retrying notification in %s seconds",
                        delay,
                    )

                    await asyncio.sleep(delay)

        # --------------------------------------------------
        # Step 6: All Attempts Failed
        # --------------------------------------------------

        await publish_undelivered_event(
            exchange=exchange,
            notification=notification,
            original_event_id=event_id,
            error_message=last_error,
        )

        # Update SQL Server only after RabbitMQ
        # confirms publication of the undelivered event.
        update_notification_status(
            notification_id=notification_id,
            status="UNDELIVERED",
            retry_count=MAX_RETRIES + 1,
        )

        logger.error(
            "Notification permanently undelivered. ID=%s",
            notification_id,
        )

        await incoming_message.ack()

    except Exception:

        logger.exception(
            "Notification processing failed. ID=%s",
            notification_id,
        )

        # Preserve the message for reprocessing.
        await incoming_message.nack(
            requeue=True
        )


# ==================================================
# Worker Main
# ==================================================

async def main():

    if not RABBITMQ_PASSWORD:

        raise RuntimeError(
            "RABBITMQ_PASSWORD environment variable is required"
        )

    logger.info(
        "Starting Notification Worker..."
    )

    connection = await aio_pika.connect_robust(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        login=RABBITMQ_USER,
        password=RABBITMQ_PASSWORD,
        virtualhost=RABBITMQ_VHOST,

        client_properties={
            "connection_name": "paylink-notification-worker",
        },
    )

    async with connection:

        channel = await connection.channel(
            publisher_confirms=True,
            on_return_raises=True,
        )

        await channel.set_qos(
            prefetch_count=10
        )

        # --------------------------------------------------
        # Declare Exchange
        # --------------------------------------------------

        exchange = await channel.declare_exchange(
            name=EXCHANGE_NAME,
            type=aio_pika.ExchangeType.TOPIC,
            durable=True,
        )

        # --------------------------------------------------
        # Declare Notification Queue
        # --------------------------------------------------

        queue = await channel.declare_queue(
            NOTIFICATIONS_QUEUE,
            durable=True,
        )

        # Only NotificationRequested events belong here.
        await queue.bind(
            exchange,
            routing_key="notification.requested",
        )

        # Remove legacy incorrect bindings.
        await queue.unbind(
            exchange,
            routing_key="payment.completed",
        )

        await queue.unbind(
            exchange,
            routing_key="payment.failed",
        )

        # --------------------------------------------------
        # Declare Undelivered Queue
        # --------------------------------------------------

        undelivered_queue = await channel.declare_queue(
            UNDELIVERED_QUEUE,
            durable=True,
        )

        await undelivered_queue.bind(
            exchange,
            routing_key="notification.undelivered",
        )

        logger.info(
            "Notification Worker listening on %s",
            NOTIFICATIONS_QUEUE,
        )

        # --------------------------------------------------
        # Consume Messages
        # --------------------------------------------------

        async with queue.iterator() as queue_iterator:

            async for message in queue_iterator:

                await process_notification(
                    incoming_message=message,
                    exchange=exchange,
                )


# ==================================================
# Entry Point
# ==================================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Notification Worker stopped"
        )