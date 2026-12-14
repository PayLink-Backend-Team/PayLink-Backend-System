import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class Account(Base):
    __tablename__ = "accounts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    national_id = Column(String(20), unique=True, nullable=True, index=True)
    phone_number = Column(String(20), unique=True, nullable=True, index=True)
    email = Column(String(100), unique=True, nullable=True, index=True)
    role = Column(String(20), nullable=False, default="CUSTOMER")
    verification_level = Column(String(20), nullable=False, default="BASIC")
    status = Column(String(32), nullable=False, default="ACTIVE")
    blocked_until = Column(DateTime, nullable=True)
    daily_spent_amount = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    daily_limit_reset_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)

    wallet = relationship(
        "Wallet", back_populates="account", uselist=False, cascade="all, delete-orphan"
    )


class Wallet(Base):
    __tablename__ = "wallets"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    account_id = Column(
        String(36), ForeignKey("accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    currency = Column(String(3), nullable=False, default="EGP")
    available_balance = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    held_balance = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)

    account = relationship("Account", back_populates="wallet")
    ledger_entries = relationship(
        "LedgerEntry", back_populates="wallet", cascade="all, delete-orphan"
    )
    holds = relationship("Hold", back_populates="wallet", cascade="all, delete-orphan")


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    wallet_id = Column(
        String(36), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_id = Column(
        String(36), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    transaction_reference = Column(String(64), unique=True, nullable=False, index=True)
    direction = Column(String(16), nullable=False)  # CREDIT or DEBIT
    amount = Column(Numeric(12, 2), nullable=False)
    balance_after = Column(Numeric(12, 2), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True)

    wallet = relationship("Wallet", back_populates="ledger_entries")


class Hold(Base):
    __tablename__ = "holds"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    wallet_id = Column(
        String(36), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_id = Column(
        String(36), ForeignKey("payments.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    amount = Column(Numeric(12, 2), nullable=False)
    status = Column(String(20), nullable=False, default="HELD")  # HELD, CAPTURED, RELEASED
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)

    wallet = relationship("Wallet", back_populates="holds")


class Biller(Base):
    __tablename__ = "billers"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(100), nullable=False)
    protocol = Column(String(32), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)

    services = relationship("BillerService", back_populates="biller", cascade="all, delete-orphan")


class BillerService(Base):
    __tablename__ = "biller_services"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    biller_id = Column(
        String(36), ForeignKey("billers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(100), nullable=False)
    min_amount = Column(Numeric(12, 2), nullable=False, default=Decimal("5.00"))
    max_amount = Column(Numeric(12, 2), nullable=False, default=Decimal("10000.00"))
    required_field_name = Column(String(50), nullable=False, default="bill_reference")
    is_active = Column(Boolean, nullable=False, default=True)

    biller = relationship("Biller", back_populates="services")
    fee_configuration = relationship(
        "FeeConfiguration", back_populates="biller_service", uselist=False
    )


class FeeConfiguration(Base):
    __tablename__ = "fee_configurations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    biller_service_id = Column(
        String(36),
        ForeignKey("biller_services.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    fee_type = Column(String(20), nullable=False)  # FIXED, PERCENTAGE, TIERED
    base_amount = Column(Numeric(12, 2), nullable=True)
    percentage_rate = Column(Numeric(5, 4), nullable=True)
    min_fee = Column(Numeric(12, 2), nullable=True)
    promo_start_date = Column(DateTime, nullable=True)
    promo_end_date = Column(DateTime, nullable=True)

    biller_service = relationship("BillerService", back_populates="fee_configuration")
    tiers = relationship(
        "FeeTier", back_populates="fee_configuration", cascade="all, delete-orphan"
    )


class FeeTier(Base):
    __tablename__ = "fee_tiers"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    fee_configuration_id = Column(
        String(36), ForeignKey("fee_configurations.id", ondelete="CASCADE"), nullable=False
    )
    up_to_amount = Column(Numeric(12, 2), nullable=True)
    fee_amount = Column(Numeric(12, 2), nullable=False)

    fee_configuration = relationship("FeeConfiguration", back_populates="tiers")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    customer_id = Column(String(36), ForeignKey("accounts.id"), nullable=False, index=True)
    agent_id = Column(String(36), ForeignKey("accounts.id"), nullable=True)
    biller_service_id = Column(String(36), ForeignKey("biller_services.id"), nullable=False)
    bill_reference = Column(String(100), nullable=False)
    biller_transaction_id = Column(String(100), nullable=True)
    bill_amount = Column(Numeric(12, 2), nullable=False)
    fee_amount = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    agent_commission = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    total_amount = Column(Numeric(12, 2), nullable=False)
    status = Column(String(32), nullable=False, default="INITIATED")
    retry_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class PaymentStatusHistory(Base):
    __tablename__ = "payment_status_history"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    payment_id = Column(
        String(36), ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status = Column(String(32), nullable=False)
    to_status = Column(String(32), nullable=False)
    trigger_event = Column(String(64), nullable=False)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class BillerCallback(Base):
    __tablename__ = "biller_callbacks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    biller_id = Column(String(36), ForeignKey("billers.id", ondelete="CASCADE"), nullable=False)
    callback_reference = Column(String(128), unique=True, nullable=False)
    payload_json = Column(Text, nullable=False)
    status = Column(String(32), nullable=False)
    received_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class SettlementFile(Base):
    __tablename__ = "settlement_files"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    biller_id = Column(String(36), ForeignKey("billers.id", ondelete="CASCADE"), nullable=False)
    settlement_date = Column(DateTime, nullable=False)
    file_name = Column(String(255), nullable=False)
    total_records = Column(Integer, nullable=False, default=0)
    matched_count = Column(Integer, nullable=False, default=0)
    discrepancy_count = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="PROCESSED")
    processed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class ReconciliationDiscrepancy(Base):
    __tablename__ = "reconciliation_discrepancies"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    settlement_id = Column(
        String(36), ForeignKey("settlement_files.id", ondelete="CASCADE"), nullable=False
    )
    payment_id = Column(String(36), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True)
    external_reference = Column(String(100), nullable=False)
    discrepancy_type = Column(String(32), nullable=False)
    expected_amount = Column(Numeric(12, 2), nullable=True)
    settled_amount = Column(Numeric(12, 2), nullable=True)
    resolution_status = Column(String(32), nullable=False, default="PENDING_REVIEW")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    payment_id = Column(String(36), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True)
    recipient_phone = Column(String(20), nullable=False)
    channel = Column(String(16), nullable=False)
    template_code = Column(String(50), nullable=True)
    message_body = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="PENDING")
    retry_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class OutboxEvent(Base):
    # Store events in the business transaction so a committed payment cannot lose its event.
    __tablename__ = "outbox_events"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    aggregate_id = Column(String(36), nullable=False, index=True)
    event_type = Column(String(100), nullable=False)
    payload_json = Column(Text, nullable=False)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class SystemConfiguration(Base):
    __tablename__ = "system_configurations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    config_key = Column(String(64), unique=True, nullable=False)
    config_value = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    actor_id = Column(String(36), nullable=True, index=True)
    action_type = Column(String(64), nullable=False, index=True)
    entity_name = Column(String(64), nullable=False)
    entity_id = Column(String(64), nullable=False, index=True)
    old_values_json = Column(Text, nullable=True)
    new_values_json = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True)
