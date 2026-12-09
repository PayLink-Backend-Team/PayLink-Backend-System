from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import LedgerEntry
from app.modules.accounts_wallet.schemas import (
    AccountRegisterRequest,
    AccountResponse,
    LedgerEntryResponse,
    TopUpRequest,
    WalletSummary,
)
from app.modules.accounts_wallet.service import (
    AccountConflictError,
    AccountNotFoundError,
    AccountsWalletService,
    InvalidAmountError,
    WalletNotFoundError,
)

accounts_router = APIRouter(prefix="/accounts", tags=["Accounts & KYC"])
wallets_router = APIRouter(prefix="/wallets", tags=["Wallets & Ledger"])


@accounts_router.post(
    "/register", response_model=AccountResponse, status_code=status.HTTP_201_CREATED
)
def register_account(payload: AccountRegisterRequest, db: Session = Depends(get_db)):
    service = AccountsWalletService(db)
    try:
        return service.register_account(
            national_id=payload.national_id,
            phone_number=payload.phone_number,
            email=payload.email,
            role=payload.role,
        )
    except AccountConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@accounts_router.get("/{account_id}", response_model=AccountResponse)
def get_account(account_id: str, db: Session = Depends(get_db)):
    service = AccountsWalletService(db)
    try:
        return service.get_account(account_id)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@accounts_router.post("/{account_id}/upgrade-kyc", response_model=AccountResponse)
def upgrade_kyc(account_id: str, db: Session = Depends(get_db)):
    service = AccountsWalletService(db)
    try:
        return service.upgrade_kyc(account_id)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@wallets_router.get("/{wallet_id}", response_model=WalletSummary)
def get_wallet(wallet_id: str, db: Session = Depends(get_db)):
    service = AccountsWalletService(db)
    try:
        return service.get_wallet(wallet_id)
    except WalletNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@wallets_router.post("/{wallet_id}/top-up", response_model=WalletSummary)
def top_up_wallet(wallet_id: str, payload: TopUpRequest, db: Session = Depends(get_db)):
    service = AccountsWalletService(db)
    try:
        wallet, _ = service.top_up(
            wallet_id=wallet_id,
            amount=payload.amount,
            transaction_reference=payload.transaction_reference,
            description=payload.description or "Wallet Top-Up",
        )
        return wallet
    except WalletNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvalidAmountError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@wallets_router.get("/{wallet_id}/ledger", response_model=List[LedgerEntryResponse])
def get_wallet_ledger(wallet_id: str, limit: int = 50, db: Session = Depends(get_db)):
    return (
        db.query(LedgerEntry)
        .filter(LedgerEntry.wallet_id == wallet_id)
        .order_by(LedgerEntry.created_at.desc())
        .limit(limit)
        .all()
    )


@wallets_router.get("/{wallet_id}/verify-ledger")
def verify_wallet_ledger(wallet_id: str, db: Session = Depends(get_db)):
    service = AccountsWalletService(db)
    try:
        return {
            "wallet_id": wallet_id,
            "ledger_invariant_valid": service.verify_ledger_invariant(wallet_id),
        }
    except WalletNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
