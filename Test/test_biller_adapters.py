"""Adapter tests: how each biller response maps to PayLink's common statuses."""

import asyncio
from decimal import Decimal

import httpx
import pytest

from app.modules.biller_integration.factory import BillerAdapterFactory, UnsupportedBillerError
from app.modules.biller_integration.interfaces import BillerPaymentStatus


@pytest.fixture
def fake_billers():
    """Override the autouse stub: these tests use the real factory."""


def _answer(monkeypatch, handler):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda *a, **kw: real_client(*a, **kw, transport=httpx.MockTransport(handler)),
    )


def _submit(code):
    adapter = BillerAdapterFactory.create(code)
    return asyncio.run(adapter.submit_payment("100001", Decimal("10.00"), "ref-1"))


def _soap(body):
    return (
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<soap:Body>{body}</soap:Body></soap:Envelope>"
    )


def test_factory_is_case_insensitive_and_rejects_unknown_codes():
    assert type(BillerAdapterFactory.create("aquaco")).__name__ == "AquaCoAdapter"
    with pytest.raises(UnsupportedBillerError):
        BillerAdapterFactory.create("NOPE")


@pytest.mark.parametrize("code", ["ELECTROCO", "AQUACO", "TOPUPNET"])
@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError])
def test_network_problems_are_unknown(monkeypatch, code, error):
    def handler(request):
        raise error("simulated", request=request)

    _answer(monkeypatch, handler)
    assert _submit(code).status == BillerPaymentStatus.UNKNOWN


@pytest.mark.parametrize(
    "code, response, expected",
    [
        ("ELECTROCO", httpx.Response(200, json={"state": "CONFIRMED"}), "CONFIRMED"),
        ("ELECTROCO", httpx.Response(200, text="not json"), "UNKNOWN"),
        ("ELECTROCO", httpx.Response(422), "FAILED"),
        ("ELECTROCO", httpx.Response(503), "UNKNOWN"),
        ("AQUACO", httpx.Response(200, text=_soap("<Status>CONFIRMED</Status>")), "CONFIRMED"),
        (
            "AQUACO",
            httpx.Response(200, text=_soap("<Fault><faultstring>No</faultstring></Fault>")),
            "FAILED",
        ),
        ("AQUACO", httpx.Response(200, text="not xml"), "UNKNOWN"),
        ("TOPUPNET", httpx.Response(202, json={"status": "accepted"}), "ACCEPTED"),
        ("TOPUPNET", httpx.Response(400), "FAILED"),
    ],
)
def test_response_mapping(monkeypatch, code, response, expected):
    _answer(monkeypatch, lambda _request: response)
    assert _submit(code).status.value == expected


def test_electroco_inquiry(monkeypatch):
    body = {"amountDuePiasters": 45000, "currency": "EGP", "billStatus": "UNPAID"}
    _answer(monkeypatch, lambda _request: httpx.Response(200, json=body))
    adapter = BillerAdapterFactory.create("ELECTROCO")
    assert asyncio.run(adapter.inquire_bill("100001")).amount_due == Decimal("450.00")
