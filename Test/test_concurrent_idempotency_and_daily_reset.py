from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.models import Account, AuditLog, Biller, BillerService, FeeConfiguration, Wallet
from app.modules.accounts_wallet.service import AccountsWalletService
from app.modules.payment_processing.service import PaymentOrchestrator


def _seed_account_and_service(db, balance="10000.00"):
    acc_svc = AccountsWalletService(db)
    cust = acc_svc.register_account("29901011234001", "+201001234001", "cust_tdd@example.com")
    acc_svc.top_up(cust.wallet.id, Decimal(balance), f"TOP-{cust.id[:8]}")

    agent = acc_svc.register_account(
        "29901011234002", "+201001234002", "agent_tdd@example.com", role="AGENT"
    )

    biller = Biller(code="ELEC_TDD", name="ElectroCo TDD", protocol="REST", is_active=True)
    db.add(biller)
    db.flush()
    srv = BillerService(
        biller_id=biller.id,
        service_code="ELEC_TDD_SRV",
        name="Electricity TDD",
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )
    db.add(srv)
    db.flush()
    db.add(
        FeeConfiguration(
            biller_service_id=srv.id,
            fee_type="FIXED",
            base_amount=Decimal("2.50"),
        )
    )
    db.commit()
    return cust.id, cust.wallet.id, agent.id, agent.wallet.id, srv.id


def test_concurrent_duplicate_idempotency_creates_single_payment(session_factory):
    db = session_factory()
    cust_id, wallet_id, _, _, srv_id = _seed_account_and_service(db, "1000.00")
    db.close()

    def run_req(_idx):
        local_db = session_factory()
        try:
            orch = PaymentOrchestrator(local_db)
            p = orch.process_payment(
                customer_id=cust_id,
                biller_service_id=srv_id,
                bill_reference="MTR-IDEMP-CONC",
                bill_amount=Decimal("200.00"),
                idempotency_key="same-concurrent-key-123",
            )
            return p.id, p.status
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        res1, res2 = list(pool.map(run_req, [1, 2]))

    assert res1[0] == res2[0]
    assert res1[1] == "COMPLETED"
    assert res2[1] == "COMPLETED"

    check_db = session_factory()
    wallet = check_db.query(Wallet).filter(Wallet.id == wallet_id).first()
    assert wallet.available_balance == Decimal("797.50")
    check_db.close()


def test_daily_limit_accumulation_exceeded_and_reset(session_factory):
    db = session_factory()
    cust_id, _, _, _, srv_id = _seed_account_and_service(db, "20000.00")
    orch = PaymentOrchestrator(db)

    # 1. Pay 4500.00 within same day -> COMPLETED
    p1 = orch.process_payment(
        customer_id=cust_id,
        biller_service_id=srv_id,
        bill_reference="DAY-1",
        bill_amount=Decimal("4500.00"),
        idempotency_key="day-1-key",
    )
    assert p1.status == "COMPLETED"

    # 2. Pay 600.00 same day -> 5100 > 5000 basic limit -> REJECTED
    p2 = orch.process_payment(
        customer_id=cust_id,
        biller_service_id=srv_id,
        bill_reference="DAY-2",
        bill_amount=Decimal("600.00"),
        idempotency_key="day-2-key",
    )
    assert p2.status == "REJECTED"

    # 3. Simulate day boundary passed (daily_limit_reset_at in the past) -> resets to 0 and allows 600.00
    acc = db.query(Account).filter(Account.id == cust_id).first()
    acc.daily_limit_reset_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
    db.commit()

    p3 = orch.process_payment(
        customer_id=cust_id,
        biller_service_id=srv_id,
        bill_reference="DAY-3",
        bill_amount=Decimal("600.00"),
        idempotency_key="day-3-key",
    )
    assert p3.status == "COMPLETED"
    db.refresh(acc)
    assert acc.daily_spent_amount == Decimal("600.00")
    assert acc.daily_limit_reset_at > datetime.now(timezone.utc).replace(tzinfo=None)
    db.close()


def test_agent_commission_and_audit_logs_recorded(session_factory):
    db = session_factory()
    cust_id, _, agent_id, agent_wallet_id, srv_id = _seed_account_and_service(db, "1000.00")
    orch = PaymentOrchestrator(db)

    p = orch.process_payment(
        customer_id=cust_id,
        biller_service_id=srv_id,
        bill_reference="AGT-01",
        bill_amount=Decimal("100.00"),
        idempotency_key="agent-audit-1",
        agent_id=agent_id,
    )
    assert p.status == "COMPLETED"
    assert p.agent_commission == Decimal("1.00")

    agent_wallet = db.query(Wallet).filter(Wallet.id == agent_wallet_id).first()
    assert agent_wallet.available_balance == Decimal("1.00")

    actions = {a.action_type for a in db.query(AuditLog).all()}
    assert "WALLET_TOP_UP" in actions
    assert "HOLD_PLACED" in actions
    assert "HOLD_CAPTURED" in actions
    assert "AGENT_COMMISSION_CREDITED" in actions
    db.close()
