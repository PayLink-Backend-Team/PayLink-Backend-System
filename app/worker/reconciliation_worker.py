import asyncio
import json
import logging
import os

from datetime import datetime, timedelta
from uuid import uuid4

import aio_pika

from sqlalchemy import or_
from sqlalchemy.orm import sessionmaker

from app.core.database import engine

from app.models import (
    Biller,
    BillerService,
    Payment,
    PaymentStatusHistory,
)

from app.modules.biller_integration.adapters import (
    ElectroCoAdapter,
    AquaCoAdapter,
    TopUpNetAdapter,
)

from app.modules.biller_integration.schemas import (
    PaymentSubmissionResult,
    BillerPaymentStatus,
)

from app.modules.payment_processing.service import (
    PaymentOrchestrator,
)

from app.modules.payment_processing.state_machine import (
    PaymentStatus,
)


# ==================================================
# Logging
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger("reconciliation_worker")


# ==================================================
# Database
# ==================================================

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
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

RECONCILIATION_QUEUE = "paylink.reconciliation"


# ==================================================
# Retry Configuration
# ==================================================

MAX_RETRIES = 3

RETRY_QUEUES = {
    1: {
        "name": "paylink.reconciliation.retry.1m",
        "delay": 60_000,
    },
    2: {
        "name": "paylink.reconciliation.retry.5m",
        "delay": 300_000,
    },
    3: {
        "name": "paylink.reconciliation.retry.15m",
        "delay": 900_000,
    },
}


# ==================================================
# Biller Adapter Factory
# ==================================================

def get_adapter(biller_code: str):

    biller_code = biller_code.lower()

    if biller_code == "electroco":
        return ElectroCoAdapter(
            base_url=os.getenv(
                "ELECTROCO_BASE_URL",
                "http://127.0.0.1:8001",
            ),
        )

    if biller_code == "aquaco":
        return AquaCoAdapter(
            base_url=os.getenv(
                "AQUACO_BASE_URL",
                "http://127.0.0.1:8002",
            ),
        )

    if biller_code == "topupnet":
        return TopUpNetAdapter(
            base_url=os.getenv(
                "TOPUPNET_BASE_URL",
                "http://127.0.0.1:8003",
            ),
        )

    raise ValueError(
        f"Unsupported biller: {biller_code}"
    )


# ==================================================
# Database Helpers
# ==================================================

def get_payment_context(payment_id: str):

    db = SessionLocal()

    try:

        payment = (
            db.query(Payment)
            .filter(Payment.id == payment_id)
            .first()
        )

        if not payment:
            return None

        biller_service = (
            db.query(BillerService)
            .filter(
                BillerService.id == payment.biller_service_id
            )
            .first()
        )

        if not biller_service:
            raise ValueError("Biller service not found")

        biller = (
            db.query(Biller)
            .filter(
                Biller.id == biller_service.biller_id
            )
            .first()
        )

        if not biller:
            raise ValueError("Biller not found")

        return {
            "payment_id": payment.id,
            "customer_id": payment.customer_id,
            "biller_code": biller.code.lower(),
            "payment_status": payment.status,
            "retry_count": payment.retry_count or 0,
        }

    finally:
        db.close()


# ==================================================
# Declare RabbitMQ Queues
# ==================================================

async def declare_retry_queues(channel):

    exchange = await channel.declare_exchange(
        EXCHANGE_NAME,
        aio_pika.ExchangeType.TOPIC,
        durable=True,
    )

    # Main reconciliation queue
    queue = await channel.declare_queue(
        RECONCILIATION_QUEUE,
        durable=True,
    )

    await queue.bind(
        exchange,
        routing_key="payment.unknown",
    )

    await queue.bind(
        exchange,
        routing_key="payment.accepted",
    )

    await queue.bind(
        exchange,
        routing_key="reconciliation.retry",
    )

    # Delayed retry queues
    for retry_config in RETRY_QUEUES.values():

        await channel.declare_queue(
            retry_config["name"],
            durable=True,
            arguments={
                "x-message-ttl": retry_config["delay"],
                "x-dead-letter-exchange": EXCHANGE_NAME,
                "x-dead-letter-routing-key": "reconciliation.retry",
            },
        )

    logger.info(
        "Reconciliation queues declared successfully"
    )

    return exchange, queue


# ==================================================
# Lock Payment
# ==================================================

def get_locked_payment(db, payment_id: str):

    query = (
        db.query(Payment)
        .filter(Payment.id == payment_id)
    )

    dialect_name = (
        db.bind.dialect.name
        if db.bind
        else ""
    )

    if dialect_name == "mssql":

        query = query.with_hint(
            Payment,
            "WITH (UPDLOCK, ROWLOCK)",
            dialect_name="mssql",
        )

    else:

        query = query.with_for_update()

    return query.first()


# ==================================================
# Publish Delayed Retry
# ==================================================

async def schedule_retry(
    channel,
    payment_id: str,
    original_event: dict,
    original_message,
    current_attempt: int,
):
    """
    Schedule the next reconciliation attempt.

    current_attempt:
        0 = Initial inquiry
        1 = First retry
        2 = Second retry
        3 = Third retry
    """

    db = SessionLocal()

    try:

        payment = get_locked_payment(
            db,
            payment_id,
        )

        if not payment:
            logger.error(
                "Cannot schedule retry. Payment %s not found",
                payment_id,
            )

            return False

        if payment.status not in (
            PaymentStatus.SENT_TO_BILLER.value,
            PaymentStatus.UNKNOWN.value,
        ):
            logger.info(
                "Retry skipped. Payment %s already settled",
                payment_id,
            )

            return False

        stored_retry_count = payment.retry_count or 0

        # Another delivery may have already scheduled
        # a newer retry for this payment.
        if stored_retry_count > current_attempt:

            logger.info(
                "Duplicate reconciliation event ignored. "
                "Payment=%s MessageAttempt=%s StoredAttempt=%s",
                payment_id,
                current_attempt,
                stored_retry_count,
            )

            return False

        # Synchronize the database counter with the
        # retry number carried by the received message.
        if stored_retry_count < current_attempt:

            payment.retry_count = current_attempt

        # All three retries have been executed.
        if current_attempt >= MAX_RETRIES:

            existing_history = (
                db.query(PaymentStatusHistory)
                .filter(
                    PaymentStatusHistory.payment_id == payment_id,
                    PaymentStatusHistory.trigger_event
                    == "RECONCILIATION_EXHAUSTED",
                )
                .first()
            )

            if not existing_history:

                db.add(
                    PaymentStatusHistory(
                        payment_id=payment.id,
                        from_status=payment.status,
                        to_status=payment.status,
                        trigger_event="RECONCILIATION_EXHAUSTED",
                        reason=(
                            "Maximum reconciliation retries exhausted. "
                            "Payment remains UNKNOWN."
                        ),
                    )
                )

            db.commit()

            logger.warning(
                "Reconciliation exhausted for payment %s",
                payment_id,
            )

            return False

        # Calculate next retry number.
        next_retry = current_attempt + 1

        retry_config = RETRY_QUEUES[next_retry]

        retry_queue_name = retry_config["name"]

        # Preserve the original event payload.
        retry_event = aio_pika.Message(
            body=json.dumps(
                original_event,
                ensure_ascii=False,
            ).encode("utf-8"),

            message_id=str(uuid4()),

            correlation_id=(
                original_message.correlation_id
                or original_message.message_id
            ),

            content_type="application/json",

            delivery_mode=(
                aio_pika.DeliveryMode.PERSISTENT
            ),

            type="ReconciliationRetry",

            headers={
                "retry_count": next_retry,
                "payment_id": payment_id,
            },
        )

        # Publish into the delayed queue.
        await channel.default_exchange.publish(
            retry_event,
            routing_key=retry_queue_name,
            mandatory=True,
        )

        # Update retry count only after RabbitMQ
        # confirms that the retry message was published.
        payment.retry_count = next_retry

        db.commit()

        logger.info(
            "Retry scheduled successfully. "
            "Payment=%s Retry=%s/%s Queue=%s",
            payment_id,
            next_retry,
            MAX_RETRIES,
            retry_queue_name,
        )

        return True

    except Exception:

        db.rollback()

        logger.exception(
            "Failed to schedule reconciliation retry for %s",
            payment_id,
        )

        raise

    finally:
        db.close()


# ==================================================
# Process Reconciliation Event
# ==================================================

async def process_reconciliation_event(
    message: aio_pika.IncomingMessage,
    channel,
):

    # --------------------------------------------------
    # Step 1: Parse Event
    # --------------------------------------------------

    try:

        event = json.loads(
            message.body.decode("utf-8")
        )

        payload = event.get(
            "payload",
            {},
        )

        payment_id = (
            payload.get("payment_id")
            or payload.get("payment_reference")
            or event.get("payment_id")
        )

        if not payment_id:
            raise ValueError(
                "Payment ID is missing from event"
            )

        # Read retry count from RabbitMQ message headers.
        headers = message.headers or {}

        current_attempt = int(
            headers.get("retry_count", 0)
        )

    except (
        json.JSONDecodeError,
        UnicodeDecodeError,
        AttributeError,
        ValueError,
        TypeError,
    ) as error:

        logger.error(
            "Invalid reconciliation event: %s",
            error,
        )

        await message.reject(
            requeue=False
        )

        return

    # --------------------------------------------------
    # Step 2: Load Payment Context
    # --------------------------------------------------

    try:

        context = get_payment_context(
            payment_id
        )

        if not context:

            logger.error(
                "Payment %s not found",
                payment_id,
            )

            await message.reject(
                requeue=False
            )

            return

        payment_status = context["payment_status"]

        # Ignore settled payments.
        if payment_status not in (
            PaymentStatus.SENT_TO_BILLER.value,
            PaymentStatus.UNKNOWN.value,
        ):

            logger.info(
                "Payment %s already settled: %s",
                payment_id,
                payment_status,
            )

            await message.ack()
            return

        stored_retry_count = context["retry_count"]

        # Ignore stale duplicate messages.
        if stored_retry_count > current_attempt:

            logger.info(
                "Stale reconciliation message ignored. "
                "Payment=%s MessageAttempt=%s StoredAttempt=%s",
                payment_id,
                current_attempt,
                stored_retry_count,
            )

            await message.ack()
            return

        # --------------------------------------------------
        # Step 3: Select Adapter
        # --------------------------------------------------

        adapter = get_adapter(
            context["biller_code"]
        )

        # --------------------------------------------------
        # Step 4: Check Existing Payment Status
        # --------------------------------------------------

        logger.info(
            "Checking Biller payment status. "
            "Payment=%s Biller=%s Attempt=%s",
            payment_id,
            context["biller_code"],
            current_attempt,
        )

        result = await adapter.check_payment_status(
            payment_reference=payment_id
        )

        # Ensure returned reference matches our payment.
        if result.payment_reference != payment_id:

            result = PaymentSubmissionResult(
                payment_reference=payment_id,
                status=BillerPaymentStatus.UNKNOWN,
                message=(
                    "Biller returned a mismatched payment reference"
                ),
            )

        # --------------------------------------------------
        # Step 5: Apply Result to Database
        # --------------------------------------------------

        db = SessionLocal()

        try:

            orchestrator = PaymentOrchestrator(db)

            payment = orchestrator._finalize_payment(
                customer_id=context["customer_id"],
                payment_id=payment_id,
                result=result,

                # Important:
                # Reconciliation must not publish another
                # payment.unknown event on every retry.
                publish_unknown_event=False,
            )

            final_status = payment.status

            logger.info(
                "Payment reconciliation result. "
                "Payment=%s Status=%s",
                payment_id,
                final_status,
            )

        finally:
            db.close()

        # --------------------------------------------------
        # Step 6: Schedule Another Retry if UNKNOWN
        # --------------------------------------------------

        if final_status == PaymentStatus.UNKNOWN.value:

            await schedule_retry(
                channel=channel,
                payment_id=payment_id,
                original_event=event,
                original_message=message,
                current_attempt=current_attempt,
            )

        # If COMPLETED or FAILED, _finalize_payment
        # already updated the Payment and inserted
        # the corresponding Outbox events.

        # Acknowledge the original event only after
        # database processing and retry scheduling.
        await message.ack()

    except Exception:

        logger.exception(
            "Reconciliation processing failed. Payment=%s",
            payment_id,
        )

        await message.nack(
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
        "Starting PayLink Reconciliation Worker..."
    )

    connection = await aio_pika.connect_robust(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        login=RABBITMQ_USER,
        password=RABBITMQ_PASSWORD,
        virtualhost=RABBITMQ_VHOST,

        client_properties={
            "connection_name": (
                "paylink-reconciliation-worker"
            ),
        },
    )

    async with connection:

        channel = await connection.channel(
            publisher_confirms=True,
            on_return_raises=True,
        )

        await channel.set_qos(
            prefetch_count=1
        )

        exchange, queue = await declare_retry_queues(
            channel
        )

        logger.info(
            "Reconciliation Worker listening on %s",
            RECONCILIATION_QUEUE,
        )

        async with queue.iterator() as queue_iterator:

            async for message in queue_iterator:

                await process_reconciliation_event(
                    message=message,
                    channel=channel,
                )


# ==================================================
# Entry Point
# ==================================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Reconciliation Worker stopped"
        )