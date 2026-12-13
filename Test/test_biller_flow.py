"""End-to-end biller flows: real adapters talking to the real mock apps in-process."""

import importlib.util
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.models import AuditLog
from app.modules.biller_integration.factory import BillerAdapterFactory

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def fake_billers():
    """Override the autouse stub: these tests use the real factory."""


def _load_mock(name):
    spec = importlib.util.spec_from_file_location(f"mock_{name}", ROOT / "mocks" / name / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def billers(monkeypatch):
    mocks = {name: _load_mock(name) for name in ("electroco", "aquaco", "topupnet")}
    failures = {}

    async def no_delay(_seconds):
        return None

    async def no_callback(*_args):
        return None

    monkeypatch.setattr(mocks["aquaco"].asyncio, "sleep", no_delay)
    monkeypatch.setattr(mocks["topupnet"], "process_topup", no_callback)

    class Router(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            host = request.url.host
            if host in failures:
                raise failures[host]("simulated", request=request)
            return await httpx.ASGITransport(app=mocks[host].app).handle_async_request(request)

    real_client = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = Router()
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    return mocks, failures


def _setup(client, biller_code, balance="1000.00"):
    account = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011230001",
            "phone_number": "+201001230001",
            "email": "flow@example.com",
        },
    ).json()
    client.post(
        f"/api/v1/wallets/{account['wallet']['id']}/top-up",
        json={"amount": balance, "transaction_reference": "TOP-FLOW"},
    )
    biller = client.post(
        "/api/v1/admin/billers", json={"code": biller_code, "name": biller_code}
    ).json()
    service = client.post(
        "/api/v1/admin/services",
        json={"biller_id": biller["id"], "service_code": f"{biller_code}_S", "name": "S"},
    ).json()
    return account, service


def _pay(client, account, service, reference, amount, key="flow-1"):
    response = client.post(
        "/api/v1/payments",
        json={
            "customer_id": account["id"],
            "biller_service_id": service["id"],
            "bill_reference": reference,
            "bill_amount": amount,
        },
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _balances(client, account):
    wallet = client.get(f"/api/v1/wallets/{account['wallet']['id']}").json()
    return Decimal(str(wallet["available_balance"])), Decimal(str(wallet["held_balance"]))


def test_electroco_payment_completes(client, billers):
    account, service = _setup(client, "ELECTROCO")
    payment = _pay(client, account, service, "100001", "450.00")
    assert payment["status"] == "COMPLETED"
    assert payment["biller_transaction_id"] == f"ELECTRO-{payment['id']}"
    assert _balances(client, account) == (Decimal("547.50"), Decimal("0.00"))


def test_hard_case_2_timeout_becomes_unknown_and_money_stays_held(client, billers):
    _, failures = billers
    account, service = _setup(client, "ELECTROCO")
    failures["electroco"] = httpx.ReadTimeout

    payment = _pay(client, account, service, "100001", "450.00")
    assert payment["status"] == "UNKNOWN"
    assert _balances(client, account) == (Decimal("547.50"), Decimal("452.50"))


def test_hard_case_3_aquaco_refusal_releases_hold(client, billers):
    account, service = _setup(client, "AQUACO")
    payment = _pay(client, account, service, "200001", "400.00")  # bill is 350
    assert payment["status"] == "REFUNDED"
    assert _balances(client, account) == (Decimal("1000.00"), Decimal("0.00"))

    history = client.get(f"/api/v1/support/payments/{payment['id']}").json()["history"]
    assert [h["to_status"] for h in history][-2:] == ["FAILED", "REFUNDED"]
    assert "exceeds bill amount" in history[-2]["reason"]


def test_hard_case_6_duplicate_callback_completes_once(client, billers, session_factory):
    account, service = _setup(client, "TOPUPNET")
    payment = _pay(client, account, service, "01012345678", "100.00")
    assert payment["status"] == "SENT_TO_BILLER"

    callback = {
        "callback_reference": "TN-CB-1",
        "payment_reference": payment["id"],
        "provider_reference": "TN-1",
        "amount": "100.00",
        "currency": "EGP",
        "status": "success",
    }
    first = client.post("/api/v1/webhooks/topupnet", json=callback)
    second = client.post("/api/v1/webhooks/topupnet", json=callback)
    assert first.json() == {"result": "processed"}
    assert second.json() == {"result": "ignored"}
    assert _balances(client, account) == (Decimal("897.50"), Decimal("0.00"))
    with session_factory() as db:
        assert db.query(AuditLog).filter_by(action_type="CALLBACK_IGNORED").count() == 1


def test_callback_with_wrong_amount_is_refused(client, billers):
    account, service = _setup(client, "TOPUPNET")
    payment = _pay(client, account, service, "01012345678", "100.00")
    response = client.post(
        "/api/v1/webhooks/topupnet",
        json={
            "callback_reference": "TN-CB-2",
            "payment_reference": payment["id"],
            "provider_reference": "TN-2",
            "amount": "1.00",
            "currency": "EGP",
            "status": "success",
        },
    )
    assert response.status_code == 409
    assert _balances(client, account)[1] == Decimal("102.50")


def test_hard_case_8_new_biller_needs_only_an_adapter(client, billers, monkeypatch):
    class NewCoAdapter:
        async def submit_payment(self, customer_reference, amount, payment_reference,
                                 callback_url=None):
            from app.modules.biller_integration.interfaces import (
                BillerPaymentResult,
                BillerPaymentStatus,
            )

            return BillerPaymentResult(payment_reference, BillerPaymentStatus.CONFIRMED)

    monkeypatch.setattr(BillerAdapterFactory, "_registry", dict(BillerAdapterFactory._registry))
    BillerAdapterFactory.register("NEWCO", NewCoAdapter)
    account, service = _setup(client, "NEWCO")
    assert _pay(client, account, service, "1", "20.00")["status"] == "COMPLETED"


def test_unsupported_biller_is_rejected_without_holding_money(client, billers):
    account, service = _setup(client, "NOADAPTER")
    assert _pay(client, account, service, "1", "20.00")["status"] == "REJECTED"
    assert _balances(client, account) == (Decimal("1000.00"), Decimal("0.00"))


def test_failed_callback_refunds_the_hold(client, billers):
    account, service = _setup(client, "TOPUPNET")
    payment = _pay(client, account, service, "01012345678", "100.00")
    response = client.post(
        "/api/v1/webhooks/topupnet",
        json={
            "callback_reference": "TN-CB-3",
            "payment_reference": payment["id"],
            "provider_reference": "TN-3",
            "amount": "100.00",
            "currency": "EGP",
            "status": "failed",
        },
    )
    assert response.json() == {"result": "processed"}
    assert _balances(client, account) == (Decimal("1000.00"), Decimal("0.00"))
