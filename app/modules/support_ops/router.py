import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    Account,
    AuditLog,
    LedgerEntry,
    Payment,
    PaymentStatusHistory,
    Wallet,
)
from app.modules.payment_processing.state_machine import (
    IllegalStateTransitionError,
    PaymentStateMachine,
    PaymentStatus,
)
from app.modules.support_ops.schemas import (
    AuditLogResponse,
    BlockActionRequest,
    RefundApproveRequest,
)

support_router = APIRouter(prefix="/support", tags=["Support & Audit"])


@support_router.get("/payments/{payment_id}")
def get_payment_history(payment_id: str, db: Session = Depends(get_db)):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")

    history = (
        db.query(PaymentStatusHistory)
        .filter(PaymentStatusHistory.payment_id == payment_id)
        .order_by(PaymentStatusHistory.created_at.asc())
        .all()
    )
    return {
        "id": payment.id,
        "idempotency_key": payment.idempotency_key,
        "status": payment.status,
        "bill_amount": payment.bill_amount,
        "fee_amount": payment.fee_amount,
        "total_amount": payment.total_amount,
        "history": [
            {
                "from_status": h.from_status,
                "to_status": h.to_status,
                "trigger_event": h.trigger_event,
                "reason": h.reason,
                "created_at": h.created_at,
            }
            for h in history
        ],
    }


@support_router.post("/accounts/{account_id}/block")
def block_account(account_id: str, payload: BlockActionRequest, db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    old_status = account.status
    account.status = "PERMANENTLY_BLOCKED"
    db.add(
        AuditLog(
            actor_id=payload.actor_id,
            action_type="ACCOUNT_BLOCKED",
            entity_name="ACCOUNTS",
            entity_id=account.id,
            old_values_json=json.dumps({"status": old_status}),
            new_values_json=json.dumps({"status": account.status, "reason": payload.reason}),
        )
    )
    db.commit()
    db.refresh(account)
    return {"id": account.id, "status": account.status}


@support_router.post("/accounts/{account_id}/unblock")
def unblock_account(account_id: str, payload: BlockActionRequest, db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    old_status = account.status
    account.status = "ACTIVE"
    account.blocked_until = None
    db.add(
        AuditLog(
            actor_id=payload.actor_id,
            action_type="ACCOUNT_UNBLOCKED",
            entity_name="ACCOUNTS",
            entity_id=account.id,
            old_values_json=json.dumps({"status": old_status}),
            new_values_json=json.dumps({"status": account.status, "reason": payload.reason}),
        )
    )
    db.commit()
    db.refresh(account)
    return {"id": account.id, "status": account.status}


@support_router.post("/payments/{payment_id}/refund")
def approve_manual_refund(
    payment_id: str, payload: RefundApproveRequest, db: Session = Depends(get_db)
):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")

    sm = PaymentStateMachine(PaymentStatus(payment.status))
    try:
        sm.approve_manual_refund()
    except IllegalStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    wallet = db.query(Wallet).filter(Wallet.account_id == payment.customer_id).first()
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer wallet not found"
        )

    wallet.available_balance += payment.total_amount
    old_status = payment.status
    payment.status = PaymentStatus.REFUNDED.value

    db.add(
        LedgerEntry(
            wallet_id=wallet.id,
            payment_id=payment.id,
            transaction_reference=f"REF-{payment.id[:12]}",
            direction="CREDIT",
            amount=payment.total_amount,
            balance_after=wallet.available_balance + wallet.held_balance,
            description=f"Support approved refund: {payload.reason}",
        )
    )
    db.add(
        PaymentStatusHistory(
            payment_id=payment.id,
            from_status=old_status,
            to_status="REFUNDED",
            trigger_event="SUPPORT_MANUAL_REFUND",
            reason=payload.reason,
        )
    )
    db.add(
        AuditLog(
            actor_id=payload.actor_id,
            action_type="MANUAL_REFUND_APPROVED",
            entity_name="PAYMENTS",
            entity_id=payment.id,
            old_values_json=json.dumps({"status": old_status}),
            new_values_json=json.dumps({"status": "REFUNDED", "amount": str(payment.total_amount)}),
        )
    )
    db.commit()
    return {"payment_id": payment.id, "status": "REFUNDED", "refunded_amount": payment.total_amount}


@support_router.get("/audit-logs", response_model=List[AuditLogResponse])
def list_audit_logs(limit: int = 50, db: Session = Depends(get_db)):
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
