from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional, Tuple


class FeeStrategy(ABC):
    @abstractmethod
    def calculate_fee(self, amount: Decimal) -> Decimal:
        pass


class FixedFeeStrategy(FeeStrategy):
    def __init__(self, fixed_amount: Decimal = Decimal("2.50")):
        self.fixed_amount = fixed_amount

    def calculate_fee(self, amount: Decimal) -> Decimal:
        return self.fixed_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class PercentageFeeStrategy(FeeStrategy):
    def __init__(
        self, percentage_rate: Decimal = Decimal("0.015"), min_fee: Decimal = Decimal("1.00")
    ):
        self.percentage_rate = percentage_rate
        self.min_fee = min_fee

    def calculate_fee(self, amount: Decimal) -> Decimal:
        return max(amount * self.percentage_rate, self.min_fee).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


class TieredFeeStrategy(FeeStrategy):
    def __init__(self, tiers: List[Tuple[Optional[Decimal], Decimal]]):
        self.tiers = tiers

    def calculate_fee(self, amount: Decimal) -> Decimal:
        for up_to, fee in self.tiers:
            if up_to is None or amount <= up_to:
                return fee.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return Decimal("0.00")


class PromotionalFeeStrategy(FeeStrategy):
    def __init__(
        self,
        base_strategy: FeeStrategy,
        promo_start: Optional[datetime],
        promo_end: Optional[datetime],
    ):
        self.base_strategy = base_strategy
        self.promo_start = promo_start
        self.promo_end = promo_end

    def calculate_fee(self, amount: Decimal) -> Decimal:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if self.promo_start and self.promo_end and self.promo_start <= now <= self.promo_end:
            return Decimal("0.00")
        return self.base_strategy.calculate_fee(amount)


def calculate_agent_commission(service_fee: Decimal, rate: Decimal = Decimal("0.40")) -> Decimal:
    return (service_fee * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
