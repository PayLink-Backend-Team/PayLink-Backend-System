import json

import httpx
import pytest

from cli import PayLinkCLI, build_parser


def _mock_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/health":
        return httpx.Response(200, json={"status": "healthy"})
    if path == "/api/v1/accounts/register":
        body = json.loads(request.content.decode())
        return httpx.Response(
            201,
            json={
                "id": "acc-1",
                "verification_level": "BASIC",
                "role": body["role"],
                "wallet": {"id": "wal-1", "available_balance": "0.00", "held_balance": "0.00"},
            },
        )
    if path == "/api/v1/wallets/wal-1/top-up":
        return httpx.Response(200, json={"id": "wal-1", "available_balance": "500.00"})
    if path == "/api/v1/billers":
        return httpx.Response(200, json=[{"code": "ELECTROCO", "services": []}])
    if path == "/api/v1/payments/fee-preview":
        return httpx.Response(200, json={"fee_amount": "2.50", "total_amount": "352.50"})
    if path == "/api/v1/payments":
        assert "Idempotency-Key" in request.headers
        return httpx.Response(201, json={"id": "pay-1", "status": "COMPLETED"})
    if path == "/api/v1/support/payments/pay-1":
        return httpx.Response(200, json={"id": "pay-1", "status": "COMPLETED", "history": []})
    return httpx.Response(404, json={"detail": "Not found"})


def test_cli_end_to_end_commands():
    cli = PayLinkCLI(transport=httpx.MockTransport(_mock_handler))
    try:
        assert cli.health()["status"] == "healthy"
        acc = cli.register("29901011234567", "+201001234567", "sara@example.com")
        assert acc["id"] == "acc-1"
        assert cli.top_up("wal-1", "500.00")["available_balance"] == "500.00"
        assert cli.list_billers()[0]["code"] == "ELECTROCO"
        assert cli.fee_preview("srv-1", "350.00")["total_amount"] == "352.50"
        pay = cli.pay_bill("acc-1", "srv-1", "MTR-100", "350.00", idempotency_key="cli-idemp-1")
        assert pay["status"] == "COMPLETED"
        assert cli.payment_status("pay-1")["status"] == "COMPLETED"

        with pytest.raises(RuntimeError):
            cli.get_wallet("missing")
    finally:
        cli.close()


def test_cli_argument_parser_supports_all_commands():
    parser = build_parser()
    args = parser.parse_args(
        ["pay", "--customer-id", "c1", "--service-id", "s1", "--bill-ref", "b1", "--amount", "100"]
    )
    assert args.command == "pay"
    assert args.amount == "100"
