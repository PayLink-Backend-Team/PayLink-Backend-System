import json
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Account, AuditLog, Payment, SystemConfiguration
from app.modules.fraud_checks.chain import (
    AccountBlockedCheck,
    DailyLimitCheck,
    FraudContext,
    FraudValidationError,
    SinglePaymentLimitCheck,
    VelocityCheck,
)


class FraudService:
    def __init__(self, db: Session):
        self.db = db
        self.chain = AccountBlockedCheck()
        self.chain.set_next(SinglePaymentLimitCheck()).set_next(DailyLimitCheck()).set_next(
            VelocityCheck()
        )

    def _get_decimal_config(self, key: str, default: str) -> Decimal:
        cfg = (
            self.db.query(SystemConfiguration).filter(SystemConfiguration.config_key == key).first()
        )
        return Decimal(cfg.config_value) if cfg else Decimal(default)

    def validate_payment(
        self, account: Account, amount: Decimal, current_payment_id: str = ""
    ) -> None:
        now = datetime.utcnow()
        cutoff = now - timedelta(seconds=60)
        recent_rows = (
            self.db.query(Payment.created_at)
            .filter(
                Payment.customer_id == account.id,
                Payment.id != current_payment_id,
                Payment.created_at >= cutoff,
                Payment.status != "REJECTED",
            )
            .all()
        )
        recent_timestamps = [r[0] for r in recent_rows]

        ctx = FraudContext(
            account_id=account.id,
            amount=amount,
            verification_level=account.verification_level,
            status=account.status,
            blocked_until=account.blocked_until,
            daily_spent_amount=account.daily_spent_amount,
            recent_payment_timestamps=recent_timestamps,
            basic_daily_limit=self._get_decimal_config("DAILY_LIMIT_BASIC", "5000.00"),
            verified_daily_limit=self._get_decimal_config("DAILY_LIMIT_VERIFIED", "30000.00"),
            min_single_payment=self._get_decimal_config("MIN_SINGLE_PAYMENT", "5.00"),
            max_single_payment=self._get_decimal_config("MAX_SINGLE_PAYMENT", "10000.00"),
            now=now,
        )

        try:
            self.chain.handle(ctx)
        except FraudValidationError as exc:
            if exc.error_code == "VELOCITY_LIMIT_EXCEEDED":
                account.status = "TEMPORARILY_BLOCKED"
                account.blocked_until = now + timedelta(minutes=10)
                self.db.add(
                    AuditLog(
                        actor_id=account.id,
                        action_type="VELOCITY_BLOCK_TRIGGERED",
                        entity_name="ACCOUNTS",
                        entity_id=account.id,
                        new_values_json=json.dumps(
                            {"blocked_until": account.blocked_until.isoformat()}
                        ),
                    )
                )
                self.db.commit()
            raise
