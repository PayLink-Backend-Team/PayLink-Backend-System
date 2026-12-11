import asyncio
import json
import logging
import os

from datetime import datetime, timedelta

import aio_pika

from sqlalchemy import or_
from sqlalchemy.orm import sessionmaker

from app.core.database import engine
from app.models import OutboxEvent


# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger("outbox_publisher")


# --------------------------------------------------
# Database
# --------------------------------------------------

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


# --------------------------------------------------
# RabbitMQ Configuration
# --------------------------------------------------

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))

RABBITMQ_USER = os.getenv("RABBITMQ_USER", "paylink")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD")
RABBITMQ_VHOST = os.getenv("RABBITMQ_VHOST", "/")

EXCHANGE_NAME = os.getenv(
    "RABBITMQ_EXCHANGE_NAME",
    "paylink.events",
)


# --------------------------------------------------
# Publisher Configuration
# --------------------------------------------------

POLL_INTERVAL = 2

MAX_PUBLISH_ATTEMPTS = 10

MAX_RETRY_DELAY = 300


# --------------------------------------------------
# Retry Delay
# --------------------------------------------------

def calculate_retry_delay(attempts: int) -> int:
    """
    Calculate exponential retry delay.

    Attempt 1: 2 seconds
    Attempt 2: 4 seconds
    Attempt 3: 8 seconds
    ...
    Maximum: 300 seconds
    """

    return min(
        2 ** attempts,
        MAX_RETRY_DELAY,
    )


# --------------------------------------------------
# Get Next Pending Event
# --------------------------------------------------

def get_next_pending_event(db):
    """
    Retrieve the oldest event that is ready for publishing.

    SQL Server uses UPDLOCK + READPAST + ROWLOCK
    to avoid multiple publishers processing the same row.
    """

    now = datetime.utcnow()

    query = (
        db.query(OutboxEvent)
        .filter(
            OutboxEvent.status == "PENDING",
            or_(
                OutboxEvent.next_attempt_at.is_(None),
                OutboxEvent.next_attempt_at <= now,
            ),
        )
        .order_by(
            OutboxEvent.created_at.asc(),
            OutboxEvent.id.asc(),
        )
    )

    dialect_name = (
        db.bind.dialect.name
        if db.bind
        else ""
    )

    if dialect_name == "mssql":

        query = query.with_hint(
            OutboxEvent,
            "WITH (UPDLOCK, READPAST, ROWLOCK)",
            dialect_name="mssql",
        )

    else:

        query = query.with_for_update(
            skip_locked=True
        )

    return query.first()


# --------------------------------------------------
# Build RabbitMQ Message
# --------------------------------------------------

def build_event_message(event: OutboxEvent):

    # payload_json stores the event payload,
    # not the complete RabbitMQ envelope.
    payload = json.loads(
        event.payload_json
    )

    if not isinstance(payload, dict):
        raise ValueError(
            "Outbox payload must be a JSON object"
        )

    # Standard event envelope.
    event_data = {
        "event_id": event.id,
        "event_type": event.event_type,
        "occurred_at": event.created_at.isoformat(),
        "payload": payload,
    }

    message_body = json.dumps(
        event_data,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    correlation_id = (
        payload.get("correlation_id")
        or payload.get("payment_id")
    )

    message = aio_pika.Message(
        body=message_body,
        message_id=event.id,
        correlation_id=(
            str(correlation_id)
            if correlation_id is not None
            else None
        ),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        type=event.event_type,
        app_id="paylink-outbox-publisher",
        headers={
            "schema_version": "1.0",
            "outbox_event_id": event.id,
        },
    )

    return message


# --------------------------------------------------
# Handle Publishing Failure
# --------------------------------------------------

def handle_publish_failure(
    db,
    event: OutboxEvent,
    error: Exception,
):
    """
    Record failed publishing attempt.

    Retry later or mark the event as FAILED
    after reaching the maximum attempts.
    """

    event.attempts += 1

    event.last_error = str(error)[:4000]

    if event.attempts >= MAX_PUBLISH_ATTEMPTS:

        event.status = "FAILED"
        event.next_attempt_at = None

        logger.error(
            "Outbox event permanently failed. ID=%s Attempts=%s",
            event.id,
            event.attempts,
        )

    else:

        delay = calculate_retry_delay(
            event.attempts
        )

        event.next_attempt_at = (
            datetime.utcnow()
            + timedelta(seconds=delay)
        )

        logger.warning(
            "Outbox publishing failed. "
            "ID=%s Attempt=%s/%s RetryIn=%s seconds",
            event.id,
            event.attempts,
            MAX_PUBLISH_ATTEMPTS,
            delay,
        )

    db.commit()


# --------------------------------------------------
# Publish One Event
# --------------------------------------------------

async def publish_one_event(exchange) -> bool:
    """
    Retrieve and publish one pending Outbox event.

    Returns:
        True: An event was processed.
        False: No event was available or processing failed.
    """

    db = SessionLocal()

    try:

        # Step 1: Retrieve and lock an event.
        event = get_next_pending_event(db)

        if event is None:

            db.rollback()
            return False

        logger.info(
            "Processing Outbox event. ID=%s Type=%s",
            event.id,
            event.event_type,
        )

        # Step 2: Build RabbitMQ message.
        try:

            message = build_event_message(event)

        except (ValueError, TypeError, json.JSONDecodeError) as error:

            event.status = "FAILED"
            event.attempts += 1
            event.last_error = str(error)[:4000]

            db.commit()

            logger.error(
                "Invalid Outbox event permanently failed. ID=%s Error=%s",
                event.id,
                error,
            )

            return True

        # Step 3: Publish to RabbitMQ.
        try:

            await exchange.publish(
                message,
                routing_key=event.routing_key,
                mandatory=True,
            )

        except Exception as error:

            # The event remains PENDING unless
            # the maximum number of attempts is reached.
            handle_publish_failure(
                db=db,
                event=event,
                error=error,
            )

            return True

        # Step 4: RabbitMQ confirmed publishing.
        event.status = "PUBLISHED"

        event.published_at = datetime.utcnow()

        event.last_error = None
        event.next_attempt_at = None

        # Step 5: Commit publishing result.
        db.commit()

        logger.info(
            "Outbox event published successfully. "
            "ID=%s RoutingKey=%s",
            event.id,
            event.routing_key,
        )

        return True

    except Exception:

        db.rollback()

        logger.exception(
            "Unexpected Outbox Publisher error"
        )

        return False

    finally:

        db.close()


# --------------------------------------------------
# Publisher Main Loop
# --------------------------------------------------

async def run_publisher(exchange):
    """
    Continuously poll SQL Server for pending events.
    """

    logger.info(
        "Outbox Publisher started. Exchange=%s",
        EXCHANGE_NAME,
    )

    while True:

        try:

            processed = await publish_one_event(
                exchange
            )

            if not processed:

                await asyncio.sleep(
                    POLL_INTERVAL
                )

        except asyncio.CancelledError:

            logger.info(
                "Outbox Publisher shutting down"
            )

            raise

        except Exception:

            logger.exception(
                "Outbox Publisher loop error"
            )

            await asyncio.sleep(
                POLL_INTERVAL
            )


# --------------------------------------------------
# Worker Main
# --------------------------------------------------

async def main():

    if not RABBITMQ_PASSWORD:

        raise RuntimeError(
            "RABBITMQ_PASSWORD environment variable is required"
        )

    logger.info(
        "Starting PayLink Outbox Publisher..."
    )

    connection = await aio_pika.connect_robust(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        login=RABBITMQ_USER,
        password=RABBITMQ_PASSWORD,
        virtualhost=RABBITMQ_VHOST,
        client_properties={
            "connection_name": "paylink-outbox-publisher",
        },
    )

    async with connection:

        channel = await connection.channel(
            publisher_confirms=True,
            on_return_raises=True,
        )

        # Declare the main event exchange.
        exchange = await channel.declare_exchange(
            name=EXCHANGE_NAME,
            type=aio_pika.ExchangeType.TOPIC,
            durable=True,
        )

        logger.info(
            "Connected to RabbitMQ successfully"
        )

        await run_publisher(exchange)


# --------------------------------------------------
# Entry Point
# --------------------------------------------------

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Outbox Publisher stopped"
        )