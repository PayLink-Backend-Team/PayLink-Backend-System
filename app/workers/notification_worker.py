"""Delivers the PENDING notifications created by the event worker."""

import logging
import os
import time

from app.core.database import SessionLocal
from app.modules.notifications.provider import LoggingProvider
from app.modules.notifications.service import NotificationDeliveryService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("paylink.notifications")


def run():
    interval = float(os.getenv("NOTIFICATION_RETRY_SECONDS", "30"))
    provider = LoggingProvider()
    while True:
        try:
            db = SessionLocal()
            try:
                NotificationDeliveryService(db, provider).deliver_pending()
            finally:
                db.close()
        except Exception:
            logger.exception("Notification delivery cycle failed")
        time.sleep(interval)


if __name__ == "__main__":
    run()
