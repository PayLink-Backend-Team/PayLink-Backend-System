from decimal import Decimal
from typing import Tuple

from sqlalchemy.orm import Session

from app.models import FeeConfiguration
from app.modules.fees_commissions.strategy import (
    FeeStrategy,
    FixedFeeStrategy,
    PercentageFeeStrategy,
    PromotionalFeeStrategy,
    TieredFeeStrategy,
    calculate_agent_commission,
)


class FeeService:
    def __init__(self, db: Session):
        self.db = db

    def get_strategy_for_service(self, biller_service_id: str) -> FeeStrategy:
        cfg = (
            self.db.query(FeeConfiguration)
            .filter(FeeConfiguration.biller_service_id == biller_service_id)
            .first()
        )
        if not cfg:
            return FixedFeeStrategy(Decimal("2.50"))

        if cfg.fee_type == "PERCENTAGE":
            base: FeeStrategy = PercentageFeeStrategy(
                percentage_rate=cfg.percentage_rate or Decimal("0.015"),
                min_fee=cfg.min_fee or Decimal("1.00"),
            )
        elif cfg.fee_type == "TIERED":
            tiers = sorted(
                cfg.tiers, key=lambda t: (t.up_to_amount is None, t.up_to_amount or Decimal("0"))
            )
            base = TieredFeeStrategy([(t.up_to_amount, t.fee_amount) for t in tiers])
        else:
            base = FixedFeeStrategy(cfg.base_amount or Decimal("2.50"))

        return PromotionalFeeStrategy(base, cfg.promo_start_date, cfg.promo_end_date)

    def compute_fee_and_total(
        self, biller_service_id: str, amount: Decimal, is_agent: bool = False
    ) -> Tuple[Decimal, Decimal, Decimal]:
        strategy = self.get_strategy_for_service(biller_service_id)
        fee = strategy.calculate_fee(amount)
        total = amount + fee
        commission = calculate_agent_commission(fee) if is_agent else Decimal("0.00")
        return fee, total, commission
