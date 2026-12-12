import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Account, AuditLog, Hold, LedgerEntry, Wallet


class AccountConflictError(Exception):
    pass


class AccountNotFoundError(Exception):
    pass


class WalletNotFoundError(Exception):
    pass


class InsufficientFundsError(Exception):
    pass


class InvalidAmountError(Exception):
    pass


class AccountsWalletService:
    """Service managing accounts, KYC tiers, dual-balance wallets, holds, and double-entry ledger."""

    def __init__(self, db: Session):
        self.db = db

    def _lock_wallet(self, wallet_id: str) -> Wallet:
        """
        Acquire a dialect-aware lock on the wallet row inside the active DB transaction.
        - Microsoft SQL Server (`mssql`): uses `WITH (UPDLOCK, ROWLOCK)` table hint.
        - Other RDBMS (e.g., PostgreSQL): uses `SELECT ... FOR UPDATE`.
        - SQLite: retains lightweight query behavior for unit tests.
        Note: ROWLOCK is a lock-granularity hint; SQL Server may still escalate under high lock counts.
        """
        query = self.db.query(Wallet).filter(Wallet.id == wallet_id)
        dialect_name = self.db.bind.dialect.name if self.db.bind else ""

        if dialect_name == "mssql":
            query = query.with_hint(Wallet, "WITH (UPDLOCK, ROWLOCK)")
        elif dialect_name != "sqlite":
            query = query.with_for_update()

        wallet = query.first()
        if not wallet:
            raise WalletNotFoundError(f"Wallet {wallet_id} not found")
        return wallet

    def _lock_wallet_by_account(self, account_id: str) -> Wallet:
        """Lock the wallet row by account_id as the first operation in a transaction."""
        query = self.db.query(Wallet).filter(Wallet.account_id == account_id)
        dialect_name = self.db.bind.dialect.name if self.db.bind else ""

        if dialect_name == "mssql":
            query = query.with_hint(Wallet, "WITH (UPDLOCK, ROWLOCK)")
        elif dialect_name != "sqlite":
            query = query.with_for_update()

        wallet = query.first()
        if not wallet:
            raise WalletNotFoundError(f"Wallet for account {account_id} not found")
        return wallet

    def _log_audit(
        self,
        actor_id: Optional[str],
        action_type: str,
        entity_name: str,
        entity_id: str,
        old_values: Optional[dict] = None,
        new_values: Optional[dict] = None,
    ) -> None:
        self.db.add(
            AuditLog(
                actor_id=actor_id,
                action_type=action_type,
                entity_name=entity_name,
                entity_id=entity_id,
                old_values_json=json.dumps(old_values) if old_values else None,
                new_values_json=json.dumps(new_values) if new_values else None,
            )
        )

    def register_account(
        self, national_id: str, phone_number: str, email: str, role: str = "CUSTOMER"
    ) -> Account:
        existing = (
            self.db.query(Account)
            .filter(
                or_(
                    Account.national_id == national_id,
                    Account.phone_number == phone_number,
                    Account.email == email,
                )
            )
            .first()
        )
        if existing:
            raise AccountConflictError(
                "Account with given national_id, phone_number, or email already exists"
            )

        account = Account(
            national_id=national_id,
            phone_number=phone_number,
            email=email,
            role=role.upper(),
            verification_level="BASIC",
            status="ACTIVE",
        )
        self.db.add(account)
        self.db.flush()

        wallet = Wallet(
            account_id=account.id,
            currency="EGP",
            available_balance=Decimal("0.00"),
            held_balance=Decimal("0.00"),
        )
        self.db.add(wallet)
        self.db.flush()

        self._log_audit(
            actor_id=account.id,
            action_type="ACCOUNT_REGISTERED",
            entity_name="ACCOUNTS",
            entity_id=account.id,
            new_values={"verification_level": "BASIC", "role": account.role},
        )
        self.db.commit()
        self.db.refresh(account)
        return account

    def get_account(self, account_id: str) -> Account:
        account = self.db.query(Account).filter(Account.id == account_id).first()
        if not account:
            raise AccountNotFoundError(f"Account {account_id} not found")
        return account

    def upgrade_kyc(self, account_id: str) -> Account:
        account = self.get_account(account_id)
        old_level = account.verification_level
        account.verification_level = "VERIFIED"
        self._log_audit(
            actor_id=account.id,
            action_type="KYC_UPGRADED",
            entity_name="ACCOUNTS",
            entity_id=account.id,
            old_values={"verification_level": old_level},
            new_values={"verification_level": "VERIFIED"},
        )
        self.db.commit()
        self.db.refresh(account)
        return account

    def get_wallet(self, wallet_id: str) -> Wallet:
        wallet = self.db.query(Wallet).filter(Wallet.id == wallet_id).first()
        if not wallet:
            raise WalletNotFoundError(f"Wallet {wallet_id} not found")
        return wallet

    def top_up(
        self,
        wallet_id: str,
        amount: Decimal,
        transaction_reference: str,
        description: str = "Wallet Top-Up",
        commit: bool = True,
    ) -> Tuple[Wallet, LedgerEntry]:
        if amount <= Decimal("0.00"):
            raise InvalidAmountError("Top-up amount must be greater than zero")

        wallet = self._lock_wallet(wallet_id)
        old_balance = wallet.available_balance
        wallet.available_balance += amount

        total_ledger_balance = wallet.available_balance + wallet.held_balance
        entry = LedgerEntry(
            wallet_id=wallet.id,
            transaction_reference=transaction_reference,
            direction="CREDIT",
            amount=amount,
            balance_after=total_ledger_balance,
            description=description,
        )
        self.db.add(entry)
        self._log_audit(
            actor_id=wallet.account_id,
            action_type="WALLET_TOP_UP",
            entity_name="WALLETS",
            entity_id=wallet.id,
            old_values={"available_balance": str(old_balance)},
            new_values={
                "available_balance": str(wallet.available_balance),
                "ref": transaction_reference,
            },
        )
        if commit:
            self.db.commit()
            self.db.refresh(wallet)
        else:
            self.db.flush()
        return wallet, entry

    def credit_agent_commission(
        self,
        wallet_id: str,
        payment_id: str,
        commission_amount: Decimal,
        transaction_reference: str,
        commit: bool = True,
    ) -> Tuple[Wallet, LedgerEntry]:
        if commission_amount <= Decimal("0.00"):
            raise InvalidAmountError("Commission amount must be greater than zero")

        wallet = self._lock_wallet(wallet_id)
        old_balance = wallet.available_balance
        wallet.available_balance += commission_amount

        total_ledger_balance = wallet.available_balance + wallet.held_balance
        entry = LedgerEntry(
            wallet_id=wallet.id,
            payment_id=payment_id,
            transaction_reference=transaction_reference,
            direction="CREDIT",
            amount=commission_amount,
            balance_after=total_ledger_balance,
            description=f"Agent 40% commission for payment {payment_id}",
        )
        self.db.add(entry)
        self._log_audit(
            actor_id=wallet.account_id,
            action_type="AGENT_COMMISSION_CREDITED",
            entity_name="WALLETS",
            entity_id=wallet.id,
            old_values={"available_balance": str(old_balance)},
            new_values={
                "available_balance": str(wallet.available_balance),
                "payment_id": payment_id,
                "commission": str(commission_amount),
            },
        )
        if commit:
            self.db.commit()
            self.db.refresh(wallet)
        else:
            self.db.flush()
        return wallet, entry

    def hold_funds(
        self, wallet_id: str, payment_id: str, amount: Decimal, commit: bool = True
    ) -> Hold:
        if amount <= Decimal("0.00"):
            raise InvalidAmountError("Hold amount must be positive")

        wallet = self._lock_wallet(wallet_id)
        if wallet.available_balance < amount:
            raise InsufficientFundsError("Insufficient available balance")

        wallet.available_balance -= amount
        wallet.held_balance += amount

        hold = Hold(wallet_id=wallet.id, payment_id=payment_id, amount=amount, status="HELD")
        self.db.add(hold)
        self._log_audit(
            actor_id=wallet.account_id,
            action_type="HOLD_PLACED",
            entity_name="HOLDS",
            entity_id=payment_id,
            new_values={"amount": str(amount)},
        )
        if commit:
            self.db.commit()
            self.db.refresh(hold)
        else:
            self.db.flush()
        return hold

    def capture_hold(
        self, wallet_id: str, payment_id: str, transaction_reference: str, commit: bool = True
    ) -> LedgerEntry:
        wallet = self._lock_wallet(wallet_id)
        hold = (
            self.db.query(Hold).filter(Hold.payment_id == payment_id, Hold.status == "HELD").first()
        )
        if not hold or wallet.held_balance < hold.amount:
            raise InvalidAmountError("Active hold not found for capture")

        wallet.held_balance -= hold.amount
        hold.status = "CAPTURED"
        hold.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        total_ledger_balance = wallet.available_balance + wallet.held_balance
        entry = LedgerEntry(
            wallet_id=wallet.id,
            payment_id=payment_id,
            transaction_reference=transaction_reference,
            direction="DEBIT",
            amount=hold.amount,
            balance_after=total_ledger_balance,
            description=f"Captured payment {payment_id}",
        )
        self.db.add(entry)
        self._log_audit(
            actor_id=wallet.account_id,
            action_type="HOLD_CAPTURED",
            entity_name="WALLETS",
            entity_id=wallet.id,
            new_values={"payment_id": payment_id, "amount": str(hold.amount)},
        )
        if commit:
            self.db.commit()
        else:
            self.db.flush()
        return entry

    def release_hold(self, wallet_id: str, payment_id: str, commit: bool = True) -> Hold:
        wallet = self._lock_wallet(wallet_id)
        hold = (
            self.db.query(Hold).filter(Hold.payment_id == payment_id, Hold.status == "HELD").first()
        )
        if not hold or wallet.held_balance < hold.amount:
            raise InvalidAmountError("Active hold not found for release")

        wallet.held_balance -= hold.amount
        wallet.available_balance += hold.amount
        hold.status = "RELEASED"
        hold.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        self._log_audit(
            actor_id=wallet.account_id,
            action_type="HOLD_RELEASED",
            entity_name="WALLETS",
            entity_id=wallet.id,
            new_values={"payment_id": payment_id, "amount": str(hold.amount)},
        )
        if commit:
            self.db.commit()
            self.db.refresh(hold)
        else:
            self.db.flush()
        return hold

    def verify_ledger_invariant(self, wallet_id: str) -> bool:
        wallet = self.get_wallet(wallet_id)
        entries = self.db.query(LedgerEntry).filter(LedgerEntry.wallet_id == wallet_id).all()

        ledger_total = Decimal("0.00")
        for entry in entries:
            if entry.direction == "CREDIT":
                ledger_total += entry.amount
            elif entry.direction == "DEBIT":
                ledger_total -= entry.amount

        return (wallet.available_balance + wallet.held_balance) == ledger_total
