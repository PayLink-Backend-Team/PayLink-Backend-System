import csv
import io
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.models import Payment, ReconciliationDiscrepancy, SettlementFile


class ReconciliationService:
    def __init__(self, db: Session):
        self.db = db

    def process_settlement_csv(
        self, biller_id: str, file_name: str, csv_content: str
    ) -> Dict[str, Any]:
        reader = csv.DictReader(io.StringIO(csv_content.strip()))
        rows = list(reader)

        settlement = SettlementFile(
            biller_id=biller_id,
            settlement_date=datetime.now(timezone.utc).replace(tzinfo=None),
            file_name=file_name,
            total_records=len(rows),
            status="PROCESSED",
        )
        self.db.add(settlement)
        self.db.flush()

        matched_count = 0
        discrepancies = []

        for row in rows:
            ext_ref = row["payment_ref"].strip()
            settled_amount = Decimal(row["amount"].strip())
            biller_status = row["status"].strip().upper()

            payment = self.db.query(Payment).filter(Payment.id == ext_ref).first()
            if not payment:
                disc = ReconciliationDiscrepancy(
                    settlement_id=settlement.id,
                    external_reference=ext_ref,
                    discrepancy_type="MISSING",
                    settled_amount=settled_amount,
                )
                self.db.add(disc)
                discrepancies.append({"external_reference": ext_ref, "type": "MISSING"})
                continue

            expected_paid = payment.status == "COMPLETED"
            biller_paid = biller_status in ("PAID", "COMPLETED")
            if expected_paid != biller_paid:
                disc = ReconciliationDiscrepancy(
                    settlement_id=settlement.id,
                    payment_id=payment.id,
                    external_reference=ext_ref,
                    discrepancy_type="STATUS_MISMATCH",
                    expected_amount=payment.bill_amount,
                    settled_amount=settled_amount,
                )
                self.db.add(disc)
                discrepancies.append({"external_reference": ext_ref, "type": "STATUS_MISMATCH"})
            elif payment.bill_amount != settled_amount:
                disc = ReconciliationDiscrepancy(
                    settlement_id=settlement.id,
                    payment_id=payment.id,
                    external_reference=ext_ref,
                    discrepancy_type="AMOUNT_MISMATCH",
                    expected_amount=payment.bill_amount,
                    settled_amount=settled_amount,
                )
                self.db.add(disc)
                discrepancies.append({"external_reference": ext_ref, "type": "AMOUNT_MISMATCH"})
            else:
                matched_count += 1

        settlement.matched_count = matched_count
        settlement.discrepancy_count = len(discrepancies)
        self.db.commit()

        return {
            "settlement_id": settlement.id,
            "total_records": len(rows),
            "matched_count": matched_count,
            "discrepancy_count": len(discrepancies),
            "discrepancies": discrepancies,
        }
