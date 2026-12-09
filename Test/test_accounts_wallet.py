from decimal import Decimal


def test_register_customer_creates_basic_account_and_wallet(client):
    res = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234567",
            "phone_number": "+201001234567",
            "email": "sara@example.com",
            "role": "CUSTOMER",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["verification_level"] == "BASIC"
    assert data["status"] == "ACTIVE"
    assert Decimal(str(data["wallet"]["available_balance"])) == Decimal("0.00")
    assert Decimal(str(data["wallet"]["held_balance"])) == Decimal("0.00")


def test_register_duplicate_phone_returns_409(client):
    payload = {
        "national_id": "29901011234567",
        "phone_number": "+201001234567",
        "email": "sara@example.com",
        "role": "CUSTOMER",
    }
    assert client.post("/api/v1/accounts/register", json=payload).status_code == 201

    dup = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901019999999",
            "phone_number": "+201001234567",
            "email": "other@example.com",
            "role": "CUSTOMER",
        },
    )
    assert dup.status_code == 409


def test_upgrade_kyc_to_verified(client):
    reg = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234567",
            "phone_number": "+201001234567",
            "email": "sara@example.com",
        },
    ).json()

    account_id = reg["id"]
    upgrade = client.post(f"/api/v1/accounts/{account_id}/upgrade-kyc")
    assert upgrade.status_code == 200
    assert upgrade.json()["verification_level"] == "VERIFIED"


def test_wallet_top_up_ledger_and_invariant(client):
    reg = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234567",
            "phone_number": "+201001234567",
            "email": "sara@example.com",
        },
    ).json()
    wallet_id = reg["wallet"]["id"]

    # Negative top-up rejected
    bad = client.post(
        f"/api/v1/wallets/{wallet_id}/top-up",
        json={"amount": "-10.00", "transaction_reference": "TOP-BAD"},
    )
    assert bad.status_code == 422

    # Valid top-up
    topup = client.post(
        f"/api/v1/wallets/{wallet_id}/top-up",
        json={
            "amount": "500.00",
            "transaction_reference": "TOP-001",
            "description": "Simulated card top-up",
        },
    )
    assert topup.status_code == 200
    assert Decimal(str(topup.json()["available_balance"])) == Decimal("500.00")

    # View balance
    bal = client.get(f"/api/v1/wallets/{wallet_id}")
    assert bal.status_code == 200
    assert Decimal(str(bal.json()["available_balance"])) == Decimal("500.00")

    # View ledger
    ledger = client.get(f"/api/v1/wallets/{wallet_id}/ledger")
    assert ledger.status_code == 200
    entries = ledger.json()
    assert len(entries) == 1
    assert entries[0]["direction"] == "CREDIT"
    assert Decimal(str(entries[0]["amount"])) == Decimal("500.00")

    # Verify ledger invariant (FR-5)
    inv = client.get(f"/api/v1/wallets/{wallet_id}/verify-ledger")
    assert inv.status_code == 200
    assert inv.json()["ledger_invariant_valid"] is True


def test_hold_capture_and_release_preserve_ledger_invariant(db_session):
    import pytest

    from app.models import Biller, BillerService, Payment
    from app.modules.accounts_wallet.service import AccountsWalletService, InsufficientFundsError

    service = AccountsWalletService(db_session)
    account = service.register_account("29901011234568", "+201001234568", "ali@example.com")
    wallet = account.wallet
    service.top_up(wallet.id, Decimal("400.00"), "TOP-HOLD-01")

    biller = Biller(code="HOLD_TEST", name="Hold Test Biller", protocol="REST", is_active=True)
    db_session.add(biller)
    db_session.flush()
    srv = BillerService(
        biller_id=biller.id,
        service_code="HOLD_SRV",
        name="Hold Test Service",
        is_active=True,
    )
    db_session.add(srv)
    db_session.flush()

    p_fail = Payment(
        idempotency_key="hold-fail-1",
        customer_id=account.id,
        biller_service_id=srv.id,
        bill_reference="H-1",
        bill_amount=Decimal("500.00"),
        total_amount=Decimal("500.00"),
    )
    p_rel = Payment(
        idempotency_key="hold-rel-1",
        customer_id=account.id,
        biller_service_id=srv.id,
        bill_reference="H-2",
        bill_amount=Decimal("150.00"),
        total_amount=Decimal("150.00"),
    )
    p_cap = Payment(
        idempotency_key="hold-cap-1",
        customer_id=account.id,
        biller_service_id=srv.id,
        bill_reference="H-3",
        bill_amount=Decimal("100.00"),
        total_amount=Decimal("100.00"),
    )
    db_session.add_all([p_fail, p_rel, p_cap])
    db_session.commit()

    # Insufficient funds check
    with pytest.raises(InsufficientFundsError):
        service.hold_funds(wallet.id, p_fail.id, Decimal("500.00"))

    # Hold and release
    service.hold_funds(wallet.id, p_rel.id, Decimal("150.00"))
    assert service.get_wallet(wallet.id).held_balance == Decimal("150.00")
    service.release_hold(wallet.id, p_rel.id)
    assert service.get_wallet(wallet.id).available_balance == Decimal("400.00")
    assert service.verify_ledger_invariant(wallet.id) is True

    # Hold and capture
    service.hold_funds(wallet.id, p_cap.id, Decimal("100.00"))
    service.capture_hold(wallet.id, p_cap.id, "CAP-01")
    assert service.get_wallet(wallet.id).available_balance == Decimal("300.00")
    assert service.get_wallet(wallet.id).held_balance == Decimal("0.00")
    assert service.verify_ledger_invariant(wallet.id) is True


def test_not_found_endpoints_return_404(client):
    assert client.get("/api/v1/accounts/missing-id").status_code == 404
    assert client.post("/api/v1/accounts/missing-id/upgrade-kyc").status_code == 404
    assert client.get("/api/v1/wallets/missing-id").status_code == 404
    assert client.get("/api/v1/wallets/missing-id/verify-ledger").status_code == 404
