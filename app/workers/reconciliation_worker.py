"""Consumes payment.unknown events and runs the delayed status inquiries."""

import json
import logging
import time

from app.core.database import SessionLocal
from app.modules.reconciliation.status_inquiry import StatusInquiryService
from app.workers.event_worker import ensure_topology, rabbit_connection

logger = logging.getLogger("paylink.reconciliation")
QUEUE = "paylink.reconciliation"


def handle_unknown(channel, method, properties, body):
    try:
        db = SessionLocal()
        try:
            StatusInquiryService(db).handle_unknown_event(json.loads(body)["payment_id"])
        finally:
            db.close()
        channel.basic_ack(delivery_tag=method.delivery_tag)
    except Exception:
        logger.exception("Reconciliation event failed; broker will redeliver it")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)


def run():
    while True:
        try:
            connection = rabbit_connection()
            channel = connection.channel()
            ensure_topology(channel)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(QUEUE, handle_unknown)
            while connection.is_open:
                connection.process_data_events(time_limit=1)
                db = SessionLocal()
                try:
                    # Small batch so slow billers do not starve the broker heartbeat.
                    StatusInquiryService(db).run_due_retries(limit=2)
                finally:
                    db.close()
        except Exception:
            logger.exception("Reconciliation worker failed; retrying shortly")
            time.sleep(5)


if __name__ == "__main__":
    run()
