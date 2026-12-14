"""initial schema matching ERD

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-12-09 19:15:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("national_id", sa.String(20), unique=True, nullable=True),
        sa.Column("phone_number", sa.String(20), unique=True, nullable=True),
        sa.Column("email", sa.String(100), unique=True, nullable=True),
        sa.Column("role", sa.String(20), nullable=False, server_default="CUSTOMER"),
        sa.Column("verification_level", sa.String(20), nullable=False, server_default="BASIC"),
        sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
        sa.Column("blocked_until", sa.DateTime(), nullable=True),
        sa.Column("daily_spent_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("daily_limit_reset_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "wallets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="EGP"),
        sa.Column("available_balance", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("held_balance", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "billers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(32), unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("protocol", sa.String(32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "biller_services",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("biller_id", sa.String(36), sa.ForeignKey("billers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service_code", sa.String(32), unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("min_amount", sa.Numeric(12, 2), nullable=False, server_default="5.00"),
        sa.Column("max_amount", sa.Numeric(12, 2), nullable=False, server_default="10000.00"),
        sa.Column("required_field_name", sa.String(50), nullable=False, server_default="bill_reference"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=False),
        sa.Column("customer_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("agent_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=True),
        sa.Column("biller_service_id", sa.String(36), sa.ForeignKey("biller_services.id"), nullable=False),
        sa.Column("bill_reference", sa.String(100), nullable=False),
        sa.Column("biller_transaction_id", sa.String(100), nullable=True),
        sa.Column("bill_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("fee_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("agent_commission", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="INITIATED"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("wallet_id", sa.String(36), sa.ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("transaction_reference", sa.String(64), unique=True, nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(12, 2), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "holds",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("wallet_id", sa.String(36), sa.ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="HELD"),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "fee_configurations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("biller_service_id", sa.String(36), sa.ForeignKey("biller_services.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("fee_type", sa.String(20), nullable=False),
        sa.Column("base_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("percentage_rate", sa.Numeric(5, 4), nullable=True),
        sa.Column("min_fee", sa.Numeric(12, 2), nullable=True),
        sa.Column("promo_start_date", sa.DateTime(), nullable=True),
        sa.Column("promo_end_date", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "fee_tiers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("fee_configuration_id", sa.String(36), sa.ForeignKey("fee_configurations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("up_to_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("fee_amount", sa.Numeric(12, 2), nullable=False),
    )
    op.create_table(
        "payment_status_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=False),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("trigger_event", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "biller_callbacks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("biller_id", sa.String(36), sa.ForeignKey("billers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("callback_reference", sa.String(128), unique=True, nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "settlement_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("biller_id", sa.String(36), sa.ForeignKey("billers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("settlement_date", sa.DateTime(), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("total_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("discrepancy_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="PROCESSED"),
        sa.Column("processed_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "reconciliation_discrepancies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("settlement_id", sa.String(36), sa.ForeignKey("settlement_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("external_reference", sa.String(100), nullable=False),
        sa.Column("discrepancy_type", sa.String(32), nullable=False),
        sa.Column("expected_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("settled_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("resolution_status", sa.String(32), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recipient_phone", sa.String(20), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("template_code", sa.String(50), nullable=True),
        sa.Column("message_body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "system_configurations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("config_key", sa.String(64), unique=True, nullable=False),
        sa.Column("config_value", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("actor_id", sa.String(36), nullable=True),
        sa.Column("action_type", sa.String(64), nullable=False),
        sa.Column("entity_name", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("old_values_json", sa.Text(), nullable=True),
        sa.Column("new_values_json", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    for table in (
        "audit_logs",
        "system_configurations",
        "notifications",
        "reconciliation_discrepancies",
        "settlement_files",
        "biller_callbacks",
        "payment_status_history",
        "fee_tiers",
        "fee_configurations",
        "holds",
        "ledger_entries",
        "payments",
        "biller_services",
        "billers",
        "wallets",
        "accounts",
    ):
        op.drop_table(table)
