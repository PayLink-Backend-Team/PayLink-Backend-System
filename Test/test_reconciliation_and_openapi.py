from decimal import Decimal

from app.modules.fees_commissions.strategy import (
    PercentageFeeStrategy,
    TieredFeeStrategy,
    calculate_agent_commission,
)


def test_reconciliation_flags_mismatch_hard_case_7(client):
    acc = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234588",
            "phone_number": "+201001234588",
            "email": "rec@example.com",
        },
    ).json()
    biller = client.post(
        "/api/v1/admin/billers",
        json={"code": "NETCO", "name": "NetCo Internet", "protocol": "CSV"},
    ).json()
    srv = client.post(
        "/api/v1/admin/services",
        json={"biller_id": biller["id"], "service_code": "NET_HOME", "name": "Fiber Home"},
    ).json()

    # Payment fails validation (wallet balance 0 -> REJECTED)
    p = client.post(
        "/api/v1/payments",
        json={
            "customer_id": acc["id"],
            "biller_service_id": srv["id"],
            "bill_reference": "NET-01",
            "bill_amount": "150.00",
        },
        headers={"Idempotency-Key": "rec-key-1"},
    ).json()
    assert p["status"] == "REJECTED"

    # Hard Case #7: Nightly settlement file lists this payment as PAID
    csv_data = f"payment_ref,amount,status\n{p['id']},150.00,PAID\n"
    rec = client.post(
        "/api/v1/reconciliation/upload",
        json={
            "biller_id": biller["id"],
            "file_name": "netco_20261209.csv",
            "csv_content": csv_data,
        },
    )
    assert rec.status_code == 200
    data = rec.json()
    assert data["discrepancy_count"] == 1
    assert data["discrepancies"][0]["type"] == "STATUS_MISMATCH"


def test_support_payment_history_and_manual_refund(client):
    acc = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234589",
            "phone_number": "+201001234589",
            "email": "ref@example.com",
        },
    ).json()
    wallet_id = acc["wallet"]["id"]
    client.post(
        f"/api/v1/wallets/{wallet_id}/top-up",
        json={"amount": "500.00", "transaction_reference": "TOP-REF-1"},
    )
    biller = client.post(
        "/api/v1/admin/billers",
        json={"code": "AQUACO", "name": "AquaCo Water", "protocol": "SOAP"},
    ).json()
    srv = client.post(
        "/api/v1/admin/services",
        json={"biller_id": biller["id"], "service_code": "WTR_HOME", "name": "Water Bill"},
    ).json()

    p = client.post(
        "/api/v1/payments",
        json={
            "customer_id": acc["id"],
            "biller_service_id": srv["id"],
            "bill_reference": "WTR-77",
            "bill_amount": "100.00",
        },
        headers={"Idempotency-Key": "ref-key-1"},
    ).json()
    assert p["status"] == "COMPLETED"

    hist = client.get(f"/api/v1/support/payments/{p['id']}")
    assert hist.status_code == 200
    assert len(hist.json()["history"]) >= 3

    refund = client.post(
        f"/api/v1/support/payments/{p['id']}/refund",
        json={"reason": "Customer dispute approved"},
    )
    assert refund.status_code == 200
    assert refund.json()["status"] == "REFUNDED"

    wallet = client.get(f"/api/v1/wallets/{wallet_id}").json()
    assert Decimal(str(wallet["available_balance"])) == Decimal("500.00")


def test_fee_strategies_and_commission():
    pct = PercentageFeeStrategy(Decimal("0.015"), Decimal("1.00"))
    assert pct.calculate_fee(Decimal("20.00")) == Decimal("1.00")
    assert pct.calculate_fee(Decimal("200.00")) == Decimal("3.00")

    tiered = TieredFeeStrategy([(Decimal("200.00"), Decimal("2.00")), (None, Decimal("4.00"))])
    assert tiered.calculate_fee(Decimal("150.00")) == Decimal("2.00")
    assert tiered.calculate_fee(Decimal("250.00")) == Decimal("4.00")

    assert calculate_agent_commission(Decimal("2.50")) == Decimal("1.00")


def test_openapi_has_at_least_20_rest_endpoints(client):
    schema = client.get("/openapi.json").json()
    endpoint_count = sum(len(methods) for methods in schema["paths"].values())
    assert endpoint_count >= 20
