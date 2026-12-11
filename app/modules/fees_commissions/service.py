from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from sqlalchemy.orm import Session

from app.models import BillerService


CENT = Decimal("0.01")
ZERO = Decimal("0.00")

DEFAULT_COMMISSION_RATE = Decimal("0.40")


class FeeService:

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _money(value: Decimal) -> Decimal:
        return value.quantize(CENT, rounding=ROUND_HALF_UP)

    @staticmethod
    def _decimal(value, default=None) -> Optional[Decimal]:
        if value is None:
            return default

        if hasattr(value, "value"):
            value = value.value

        return Decimal(str(value))

    @staticmethod
    def _config_value(config, names, default=None):
        if config is None:
            return default

        for name in names:
            value = getattr(config, name, None)

            if value is not None:
                return value

        return default

    @staticmethod
    def _normalize_rate(rate: Decimal) -> Decimal:
        """
        Accepts both:
            0.40 = 40%
            40   = 40%
        """
        if abs(rate) > Decimal("1"):
            return rate / Decimal("100")

        return rate

    @staticmethod
    def _parse_datetime(value):
        if value is None:
            return None

        if isinstance(value, datetime):
            return value

        if isinstance(value, date):
            return datetime.combine(value, datetime.min.time())

        if isinstance(value, str):
            return datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

        return None

    def _promotion_is_active(self, config) -> bool:

        if config is None:
            return False

        enabled = self._config_value(
            config,
            (
                "is_promotion_active",
                "promotion_enabled",
                "is_promotional",
            ),
            False,
        )

        start = self._config_value(
            config,
            (
                "promotion_start",
                "promotion_start_date",
                "promo_start",
                "promotion_starts_at",
            ),
        )

        end = self._config_value(
            config,
            (
                "promotion_end",
                "promotion_end_date",
                "promo_end",
                "promotion_ends_at",
            ),
        )

        start = self._parse_datetime(start)
        end = self._parse_datetime(end)

        if start is None or end is None:
            return bool(enabled)

        if start.tzinfo:
            now = datetime.now(start.tzinfo)
        else:
            now = datetime.utcnow()

        return start <= now <= end

    def _configured_fee(
        self,
        config,
        amount: Decimal,
    ) -> Optional[Decimal]:

        if config is None:
            return None

        # Promotion: zero service fee during the configured period.
        if self._promotion_is_active(config):
            return ZERO

        fee_type = self._config_value(
            config,
            (
                "fee_type",
                "calculation_type",
                "pricing_type",
                "calculation_method",
            ),
        )

        if hasattr(fee_type, "value"):
            fee_type = fee_type.value

        fee_type = (
            str(fee_type).strip().lower()
            if fee_type is not None
            else ""
        )

        # Fixed fee.
        fixed_fee = self._config_value(
            config,
            (
                "fixed_fee",
                "fixed_amount",
                "flat_fee",
                "fee_amount",
                "fee_value",
            ),
        )

        if "fixed" in fee_type:
            if fixed_fee is None:
                raise ValueError(
                    "Fixed fee configuration has no fixed fee value"
                )

            return self._decimal(fixed_fee)

        # Percentage fee.
        percentage = self._config_value(
            config,
            (
                "percentage_rate",
                "percent_rate",
                "fee_percentage",
                "percentage",
                "rate",
            ),
        )

        if any(word in fee_type for word in ("percent", "percentage")):

            if percentage is None:
                raise ValueError(
                    "Percentage fee configuration has no rate"
                )

            rate = self._normalize_rate(
                self._decimal(percentage)
            )

            fee = amount * rate

            minimum_fee = self._config_value(
                config,
                ("minimum_fee", "min_fee"),
            )

            maximum_fee = self._config_value(
                config,
                ("maximum_fee", "max_fee"),
            )

            if minimum_fee is not None:
                fee = max(
                    fee,
                    self._decimal(minimum_fee),
                )

            if maximum_fee is not None:
                fee = min(
                    fee,
                    self._decimal(maximum_fee),
                )

            return fee

        # Tiered fee.
        if "tier" in fee_type:

            threshold = self._config_value(
                config,
                (
                    "tier_threshold",
                    "threshold_amount",
                    "threshold",
                ),
            )

            lower_fee = self._config_value(
                config,
                (
                    "tier_fee_below",
                    "fee_below_threshold",
                    "lower_tier_fee",
                    "fee_up_to_threshold",
                    "lower_fee",
                ),
            )

            upper_fee = self._config_value(
                config,
                (
                    "tier_fee_above",
                    "fee_above_threshold",
                    "upper_tier_fee",
                    "fee_over_threshold",
                    "upper_fee",
                ),
            )

            if (
                threshold is None
                or lower_fee is None
                or upper_fee is None
            ):
                raise ValueError(
                    "Tiered fee configuration is incomplete"
                )

            threshold = self._decimal(threshold)

            if amount <= threshold:
                return self._decimal(lower_fee)

            return self._decimal(upper_fee)

        # Support configurations that expose values without fee_type.
        if fixed_fee is not None:
            return self._decimal(fixed_fee)

        return None

    @staticmethod
    def _default_fee(
        biller_service: BillerService,
        amount: Decimal,
    ) -> Decimal:

        biller = biller_service.biller

        identifiers = [
            biller_service.service_code or "",
            biller_service.name or "",
        ]

        if biller:
            identifiers.extend(
                [
                    biller.code or "",
                    biller.name or "",
                ]
            )

        service_description = " ".join(
            identifiers
        ).lower()

        # Electricity and water: fixed 2.50 EGP.
        if any(
            word in service_description
            for word in (
                "electricity",
                "electric",
                "water",
                "electroco",
                "aquaco",
            )
        ):
            return Decimal("2.50")

        # Mobile top-up: 1.5%, minimum 1 EGP.
        if any(
            word in service_description
            for word in (
                "mobile",
                "topup",
                "top-up",
                "recharge",
            )
        ):
            fee = amount * Decimal("0.015")

            return max(
                fee,
                Decimal("1.00"),
            )

        # Internet: 2 EGP up to 200 EGP, otherwise 4 EGP.
        if "internet" in service_description:
            if amount <= Decimal("200.00"):
                return Decimal("2.00")

            return Decimal("4.00")

        raise ValueError(
            "No fee configuration found for biller service: "
            f"{biller_service.service_code}"
        )

    def compute_fee_and_total(
        self,
        biller_service_id: str,
        amount: Decimal,
        is_agent: bool = False,
    ):

        amount = self._decimal(amount)

        if amount is None or amount <= ZERO:
            raise ValueError(
                "Payment amount must be greater than zero"
            )

        # Retrieve biller service.
        biller_service = (
            self.db.query(BillerService)
            .filter(
                BillerService.id == biller_service_id
            )
            .first()
        )

        if not biller_service:
            raise ValueError(
                "Biller service not found"
            )

        if not biller_service.is_active:
            raise ValueError(
                "Biller service is inactive"
            )

        # Retrieve its fee configuration.
        fee_configuration = biller_service.fee_configuration

        # Calculate service fee from configuration first.
        fee_amount = self._configured_fee(
            config=fee_configuration,
            amount=amount,
        )

        # Use project default rules if no custom configuration exists.
        if fee_amount is None:
            fee_amount = self._default_fee(
                biller_service=biller_service,
                amount=amount,
            )

        fee_amount = self._money(fee_amount)

        total_amount = self._money(
            amount + fee_amount
        )

        # Agent commission: 40% of service fee.
        if is_agent:
            commission = self._config_value(
                fee_configuration,
                (
                    "agent_commission_rate",
                    "commission_rate",
                    "agent_commission_percentage",
                ),
            )

            if commission is None:
                commission_rate = DEFAULT_COMMISSION_RATE
            else:
                commission_rate = self._normalize_rate(
                    self._decimal(commission)
                )

            agent_commission = self._money(
                fee_amount * commission_rate
            )

        else:
            agent_commission = ZERO

        return (
            fee_amount,
            total_amount,
            agent_commission,
        )