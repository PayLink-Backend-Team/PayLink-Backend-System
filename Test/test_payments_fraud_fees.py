from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from app.models import OutboxEvent


def _setup_customer_and_service(client, initial_balance="1000.00"):
    acc = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234599",
            "phone_number": "+201001234599",
            "email": "pay@example.com",
        },
    ).json()
    wallet_id = acc["wallet"]["id"]
    client.post(
        f"/api/v1/wallets/{wallet_id}/top-up",
        json={"amount": initial_balance, "transaction_reference": f"TOP-{acc['id'][:8]}"},
    )
    biller = client.post(
        "/api/v1/admin/billers",
        json={"code": "ELECTROCO", "name": "ElectroCo", "protocol": "REST"},
    ).json()
    srv = client.post(
        "/api/v1/admin/services",
        json={
            "biller_id": biller["id"],
            "service_code": "ELEC_HOME",
            "name": "Home Electricity",
            "fee_type": "FIXED",
            "base_amount": "2.50",
        },
    ).json()
    return acc, srv


def test_fee_preview_and_payment_idempotency_hard_case_1(client, db_session):
    acc, srv = _setup_customer_and_service(client, "1000.00")

    preview = client.post(
        "/api/v1/payments/fee-preview",
        json={"biller_service_id": srv["id"], "amount": "350.00"},
    )
    assert preview.status_code == 200
    assert Decimal(str(preview.json()["fee_amount"])) == Decimal("2.50")
    assert Decimal(str(preview.json()["total_amount"])) == Decimal("352.50")

    payload = {
        "customer_id": acc["id"],
        "biller_service_id": srv["id"],
        "bill_reference": "MTR-1001",
        "bill_amount": "350.00",
    }
    p1 = client.post("/api/v1/payments", json=payload, headers={"Idempotency-Key": "idemp-001"})
    assert p1.status_code == 201
    assert p1.json()["status"] == "COMPLETED"

    # Hard Case #1: Duplicate request with same Idempotency-Key returns same result without double charge
    p2 = client.post("/api/v1/payments", json=payload, headers={"Idempotency-Key": "idemp-001"})
    assert p2.status_code == 201
    assert p2.json()["id"] == p1.json()["id"]

    # The payment result and its asynchronous event are persisted exactly once.
    events = db_session.query(OutboxEvent).filter_by(aggregate_id=p1.json()["id"]).all()
    assert len(events) == 1
    assert events[0].event_type == "payment.completed"

    wallet = client.get(f"/api/v1/wallets/{acc['wallet']['id']}").json()
    assert Decimal(str(wallet["available_balance"])) == Decimal("647.50")


def test_velocity_rule_blocks_6th_payment_in_60_seconds(client):
    acc, srv = _setup_customer_and_service(client, "5000.00")

    for i in range(5):
        res = client.post(
            "/api/v1/payments",
            json={
                "customer_id": acc["id"],
                "biller_service_id": srv["id"],
                "bill_reference": f"MTR-{i}",
                "bill_amount": "10.00",
            },
            headers={"Idempotency-Key": f"vel-{i}"},
        )
        assert res.status_code == 201
        assert res.json()["status"] == "COMPLETED"

    # 6th payment within 60 seconds triggers 10-minute velocity block (FR-19)
    sixth = client.post(
        "/api/v1/payments",
        json={
            "customer_id": acc["id"],
            "biller_service_id": srv["id"],
            "bill_reference": "MTR-6",
            "bill_amount": "10.00",
        },
        headers={"Idempotency-Key": "vel-5"},
    )
    assert sixth.status_code == 201
    assert sixth.json()["status"] == "REJECTED"

    acc_after = client.get(f"/api/v1/accounts/{acc['id']}").json()
    assert acc_after["status"] == "TEMPORARILY_BLOCKED"


def test_concurrent_payments_never_negative_hard_case_4(client):
    """Hard Case #4: Two payments arrive simultaneously and balance covers only one."""
    acc, srv = _setup_customer_and_service(client, "400.00")

    def fire(idx):
        return client.post(
            "/api/v1/payments",
            json={
                "customer_id": acc["id"],
                "biller_service_id": srv["id"],
                "bill_reference": f"CONC-{idx}",
                "bill_amount": "350.00",
            },
            headers={"Idempotency-Key": f"conc-key-{idx}"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = list(pool.map(fire, [1, 2]))

    statuses = sorted([r1.json()["status"], r2.json()["status"]])
    assert statuses == ["COMPLETED", "REJECTED"]

    wallet = client.get(f"/api/v1/wallets/{acc['wallet']['id']}").json()
    assert Decimal(str(wallet["available_balance"])) >= Decimal("0.00")
    assert Decimal(str(wallet["available_balance"])) == Decimal("47.50")
