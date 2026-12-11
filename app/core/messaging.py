import json
import logging

from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Mapping
from uuid import UUID, uuid4

import aio_pika

from fastapi import FastAPI


logger = logging.getLogger(__name__)


# --------------------------------------------------
# Event Routing Keys
# --------------------------------------------------

PAYMENT_COMPLETED = "payment.completed"
PAYMENT_FAILED = "payment.failed"
PAYMENT_UNKNOWN = "payment.unknown"
PAYMENT_ACCEPTED = "payment.accepted"

NOTIFICATION_REQUESTED = "notification.requested"


# --------------------------------------------------
# Custom Exceptions
# --------------------------------------------------

class MessagingError(Exception):
    """Raised when an event cannot be published to RabbitMQ."""


# --------------------------------------------------
# JSON Serialization
# --------------------------------------------------

def _json_serializer(value: Any):

    if isinstance(value, Decimal):
        return format(value, "f")

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, Enum):
        return value.value

    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")

    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON serializable"
    )


# --------------------------------------------------
# Publish Event
# --------------------------------------------------

async def publish_event(
    app: FastAPI,
    *,
    routing_key: str,
    event_type: str,
    payload: Mapping[str, Any],
    event_id: str | None = None,
    correlation_id: str | None = None,
) -> str:
    """
    Publish an event to the PayLink RabbitMQ exchange.

    Args:
        app: FastAPI application instance.
        routing_key: RabbitMQ topic routing key.
        event_type: Logical event name.
        payload: Event data.
        event_id: Optional unique event identifier.
        correlation_id: Optional identifier linking related events.

    Returns:
        The published event ID.

    Raises:
        MessagingError: If RabbitMQ is unavailable or publishing fails.
    """

    connection = getattr(
        app.state,
        "rabbitmq_connection",
        None,
    )

    exchange = getattr(
        app.state,
        "rabbitmq_exchange",
        None,
    )

    if (
        connection is None
        or exchange is None
        or connection.is_closed
    ):
        raise MessagingError(
            "RabbitMQ connection or exchange is unavailable"
        )

    # Wait until a robust connection is ready.
    try:
        await connection.ready()

        generated_event_id = event_id or str(uuid4())

        occurred_at = datetime.now(
            timezone.utc
        ).isoformat()

        # Standard event envelope.
        event_data = {
            "event_id": generated_event_id,
            "event_type": event_type,
            "occurred_at": occurred_at,
            "payload": dict(payload),
        }

        message_body = json.dumps(
            event_data,
            default=_json_serializer,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")

        message = aio_pika.Message(
            body=message_body,
            message_id=generated_event_id,
            correlation_id=correlation_id,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            type=event_type,
            app_id="paylink-api",
            headers={
                "schema_version": "1.0",
            },
        )

        # Publish with mandatory routing and publisher confirmation.
        await exchange.publish(
            message,
            routing_key=routing_key,
            mandatory=True,
        )

        logger.info(
            "Event published successfully: type=%s id=%s routing_key=%s",
            event_type,
            generated_event_id,
            routing_key,
        )

        return generated_event_id

    except Exception as exc:

        logger.exception(
            "Failed to publish event: type=%s routing_key=%s",
            event_type,
            routing_key,
        )

        raise MessagingError(
            f"Failed to publish event '{event_type}'"
        ) from excs