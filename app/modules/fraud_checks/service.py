import json
from datetime import datetime, timedelta, timezone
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

    @staticmethod
    def _next_day_boundary(now: datetime) -> datetime:
        return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    def _apply_daily_reset_if_due(self, account: Account, now: datetime) -> None:
        next_boundary = self._next_day_boundary(now)
        if account.daily_limit_reset_at is None:
            account.daily_limit_reset_at = next_boundary
            self.db.flush()
            return

        if now >= account.daily_limit_reset_at:
            old_spent = account.daily_spent_amount
            account.daily_spent_amount = Decimal("0.00")
            account.daily_limit_reset_at = next_boundary
            self.db.add(
                AuditLog(
                    actor_id=account.id,
                    action_type="DAILY_LIMIT_RESET",
                    entity_name="ACCOUNTS",
                    entity_id=account.id,
                    old_values_json=json.dumps({"daily_spent_amount": str(old_spent)}),
                    new_values_json=json.dumps(
                        {
                            "daily_spent_amount": "0.00",
                            "daily_limit_reset_at": next_boundary.isoformat(),
                        }
                    ),
                )
            )
            self.db.flush()

    def validate_payment(
        self, account: Account, amount: Decimal, current_payment_id: str = ""
    ) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        self._apply_daily_reset_if_due(account, now)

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
                self.db.flush()
            raise
