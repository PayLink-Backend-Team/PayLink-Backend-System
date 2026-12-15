import logging

from sqlalchemy.orm import Session

from app.models import Notification
from app.modules.notifications.provider import NotificationProvider

logger = logging.getLogger("paylink.notifications")

MAX_RETRIES = 3


class NotificationDeliveryService:
    """Sends PENDING rows. A row gets one attempt per call, then up to MAX_RETRIES more."""

    def __init__(self, db: Session, provider: NotificationProvider):
        self.db = db
        self.provider = provider

    def deliver_pending(self, limit: int = 100) -> None:
        pending = (
            self.db.query(Notification)
            .filter(Notification.status == "PENDING")
            .order_by(Notification.created_at)
            .limit(limit)
            .all()
        )
        for notification in pending:
            try:
                self.provider.send(
                    notification.channel,
                    notification.recipient_phone,
                    notification.message_body,
                )
                notification.status = "SENT"
            except Exception:
                logger.warning("Delivery failed for notification %s", notification.id)
                if notification.retry_count >= MAX_RETRIES:
                    notification.status = "UNDELIVERED"
                else:
                    notification.retry_count += 1
            self.db.commit()
