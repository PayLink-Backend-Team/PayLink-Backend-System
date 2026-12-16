"""ElectroCo API v2: new field names, amounts in piasters, signed requests."""

import asyncio
import importlib.util
import json
import time
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.modules.biller_integration.adapters.electroco import ElectroCoAdapter

ROOT = Path(__file__).resolve().parents[1]


def _mock_app():
    spec = importlib.util.spec_from_file_location(
        "mock_electroco_v2", ROOT / "mocks" / "electroco" / "main.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app


@pytest.fixture
def wire(monkeypatch):
    """Run the adapter against the real mock and record what goes over the wire."""
    transport = httpx.ASGITransport(app=_mock_app())
    sent = []

    class Recorder(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            sent.append(request)
            return await transport.handle_async_request(request)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda *a, **kw: real_client(*a, **kw, transport=Recorder())
    )
    return sent


def test_payment_uses_v2_fields_piasters_and_signature(wire):
    result = asyncio.run(
        ElectroCoAdapter().submit_payment("100002", Decimal("275.50"), "ref-v2")
    )
    assert result.status.value == "CONFIRMED"
    request = wire[-1]
    assert request.url.path == "/api/v2/payments"
    assert json.loads(request.content) == {
        "meterId": "100002",
        "amountPiasters": 27550,
        "transactionRef": "ref-v2",
    }
    assert request.headers["X-Signature"] and request.headers["X-Timestamp"]


def test_inquiry_and_status_are_signed_and_converted(wire):
    adapter = ElectroCoAdapter()
    assert asyncio.run(adapter.inquire_bill("100001")).amount_due == Decimal("450.00")
    asyncio.run(adapter.submit_payment("100001", Decimal("450.00"), "ref-s"))
    assert asyncio.run(adapter.get_payment_status("ref-s")).status.value == "CONFIRMED"
    assert all("X-Signature" in request.headers for request in wire)


def test_wrong_secret_is_refused(wire):
    result = asyncio.run(
        ElectroCoAdapter(secret="wrong").submit_payment("100001", Decimal("450.00"), "bad")
    )
    assert result.status.value == "FAILED"


@pytest.mark.parametrize("case", ["unsigned", "stale", "tampered"])
def test_mock_rejects_invalid_requests(wire, case):
    adapter = ElectroCoAdapter()
    asyncio.run(adapter.submit_payment("100001", Decimal("450.00"), "ref-t"))
    good = wire[-1]
    headers = dict(good.headers)
    body = good.content
    if case == "unsigned":
        del headers["x-signature"]
    elif case == "stale":
        headers["x-timestamp"] = str(int(time.time()) - 3600)
    else:
        body = body.replace(b"45000", b"100")
        del headers["content-length"]

    async def replay():
        async with httpx.AsyncClient(base_url=adapter.base_url) as client:
            return await client.post("/api/v2/payments", content=body, headers=headers)

    assert asyncio.run(replay()).status_code == 401
