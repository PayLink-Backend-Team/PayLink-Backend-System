from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional


class FraudValidationError(Exception):
    def __init__(self, error_code: str, message: str):
        self.error_code = error_code
        self.message = message
        super().__init__(f"[{error_code}] {message}")


@dataclass
class FraudContext:
    account_id: str
    amount: Decimal
    verification_level: str
    status: str
    blocked_until: Optional[datetime]
    daily_spent_amount: Decimal
    recent_payment_timestamps: List[datetime]
    basic_daily_limit: Decimal = Decimal("5000.00")
    verified_daily_limit: Decimal = Decimal("30000.00")
    min_single_payment: Decimal = Decimal("5.00")
    max_single_payment: Decimal = Decimal("10000.00")
    velocity_max_payments: int = 5
    velocity_window_seconds: int = 60
    now: Optional[datetime] = None


class FraudCheckHandler(ABC):
    def __init__(self):
        self._next: Optional["FraudCheckHandler"] = None

    def set_next(self, handler: "FraudCheckHandler") -> "FraudCheckHandler":
        self._next = handler
        return handler

    def handle(self, ctx: FraudContext) -> bool:
        self.check(ctx)
        if self._next:
            return self._next.handle(ctx)
        return True

    @abstractmethod
    def check(self, ctx: FraudContext) -> None:
        pass


class AccountBlockedCheck(FraudCheckHandler):
    def check(self, ctx: FraudContext) -> None:
        now = ctx.now or datetime.now(timezone.utc).replace(tzinfo=None)
        if ctx.status == "PERMANENTLY_BLOCKED":
            raise FraudValidationError("ACCOUNT_BLOCKED", "Account is permanently blocked")
        if ctx.status == "TEMPORARILY_BLOCKED":
            if ctx.blocked_until and now < ctx.blocked_until:
                raise FraudValidationError("ACCOUNT_BLOCKED", "Account is temporarily blocked")


class SinglePaymentLimitCheck(FraudCheckHandler):
    def check(self, ctx: FraudContext) -> None:
        if ctx.amount < ctx.min_single_payment:
            raise FraudValidationError(
                "SINGLE_LIMIT_MIN", f"Amount {ctx.amount} is below minimum {ctx.min_single_payment}"
            )
        if ctx.amount > ctx.max_single_payment:
            raise FraudValidationError(
                "SINGLE_LIMIT_MAX", f"Amount {ctx.amount} exceeds maximum {ctx.max_single_payment}"
            )


class DailyLimitCheck(FraudCheckHandler):
    def check(self, ctx: FraudContext) -> None:
        limit = (
            ctx.verified_daily_limit
            if ctx.verification_level == "VERIFIED"
            else ctx.basic_daily_limit
        )
        if ctx.daily_spent_amount + ctx.amount > limit:
            raise FraudValidationError(
                "DAILY_LIMIT_EXCEEDED",
                f"Daily limit {limit} EGP exceeded",
            )


class VelocityCheck(FraudCheckHandler):
    def check(self, ctx: FraudContext) -> None:
        now = ctx.now or datetime.now(timezone.utc).replace(tzinfo=None)
        cutoff = now - timedelta(seconds=ctx.velocity_window_seconds)
        recent = [ts for ts in ctx.recent_payment_timestamps if ts >= cutoff]
        if len(recent) >= ctx.velocity_max_payments:
            raise FraudValidationError(
                "VELOCITY_LIMIT_EXCEEDED",
                f"More than {ctx.velocity_max_payments} payments in {ctx.velocity_window_seconds}s",
            )
