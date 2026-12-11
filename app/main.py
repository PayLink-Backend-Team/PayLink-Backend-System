import asyncio
import logging
import os

import aio_pika

from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.core.database import Base, engine

from app.modules.accounts_wallet import accounts_router, wallets_router
from app.modules.biller_catalog import admin_router, billers_router
from app.modules.payment_processing import payments_router
from app.modules.reconciliation import reconciliation_router
from app.modules.support_ops import support_router
from app.modules.biller_integration.router import (
    router as biller_integration_router,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# RabbitMQ Configuration
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "paylink")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD")
RABBITMQ_VHOST = os.getenv("RABBITMQ_VHOST", "/")

EXCHANGE_NAME = "paylink.events"

RECONCILIATION_QUEUE = "paylink.reconciliation"
NOTIFICATIONS_QUEUE = "paylink.notifications"


Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):

    connection = None

    try:
        # Connect to RabbitMQ
        if not RABBITMQ_PASSWORD:
            raise RuntimeError(
                "RABBITMQ_PASSWORD environment variable is required"
            )

        for attempt in range(1, 11):
            try:
                connection = await aio_pika.connect_robust(
                    host=RABBITMQ_HOST,
                    port=RABBITMQ_PORT,
                    login=RABBITMQ_USER,
                    password=RABBITMQ_PASSWORD,
                    virtualhost=RABBITMQ_VHOST,
                    timeout=5,
                    client_properties={
                        "connection_name": "paylink-api"
                    },
                )

                break

            except Exception:
                logger.exception(
                    "RabbitMQ connection attempt %s failed",
                    attempt,
                )

                if attempt == 10:
                    raise

                await asyncio.sleep(3)

        # Create channel
        channel = await connection.channel(
            publisher_confirms=True,
            on_return_raises=True,
        )

        # Declare main exchange
        exchange = await channel.declare_exchange(
            name=EXCHANGE_NAME,
            type=aio_pika.ExchangeType.TOPIC,
            durable=True,
        )

        # ------------------------------------------
        # Reconciliation Queue
        # ------------------------------------------

        reconciliation_queue = await channel.declare_queue(
            RECONCILIATION_QUEUE,
            durable=True,
        )

        await reconciliation_queue.bind(
            exchange,
            routing_key="payment.unknown",
        )

        await reconciliation_queue.bind(
            exchange,
            routing_key="payment.accepted",
        )

        # ------------------------------------------
        # Notifications Queue
        # ------------------------------------------

        notifications_queue = await channel.declare_queue(
            NOTIFICATIONS_QUEUE,
            durable=True,
        )

        await notifications_queue.bind(
            exchange,
            routing_key="notification.requested",
        )

        await notifications_queue.bind(
            exchange,
            routing_key="payment.completed",
        )

        await notifications_queue.bind(
            exchange,
            routing_key="payment.failed",
        )

        # Store RabbitMQ objects
        app.state.rabbitmq_connection = connection
        app.state.rabbitmq_channel = channel
        app.state.rabbitmq_exchange = exchange

        logger.info("RabbitMQ connected successfully")
        logger.info("RabbitMQ queues declared and bound")

        yield

    finally:
        if connection and not connection.is_closed:
            await connection.close()
            logger.info("RabbitMQ connection closed")


app = FastAPI(
    title="PayLink API",
    description="Backend System for Digital Wallet and Bill Payments",
    version="0.2.0",
    lifespan=lifespan,
)


# Routers
app.include_router(accounts_router, prefix="/api/v1")
app.include_router(wallets_router, prefix="/api/v1")
app.include_router(billers_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(support_router, prefix="/api/v1")
app.include_router(payments_router, prefix="/api/v1")
app.include_router(reconciliation_router, prefix="/api/v1")
app.include_router(biller_integration_router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy"}