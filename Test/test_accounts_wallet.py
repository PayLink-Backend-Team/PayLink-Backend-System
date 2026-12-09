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
