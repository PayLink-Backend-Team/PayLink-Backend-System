"""Simple command-line client for demonstrating and testing PayLink API workflows."""

import argparse
import json
import sys
import uuid
from typing import Any, Dict, Optional

import httpx


class PayLinkCLI:
    """HTTP client wrapper around the PayLink REST API."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        transport: Optional[httpx.BaseTransport] = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(base_url=self.base_url, transport=transport, timeout=15.0)

    def close(self) -> None:
        self.client.close()

    def _handle(self, response: httpx.Response) -> Any:
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text}")
        return response.json()

    def health(self) -> Dict[str, Any]:
        return self._handle(self.client.get("/health"))

    def register(
        self, national_id: str, phone_number: str, email: str, role: str = "CUSTOMER"
    ) -> Dict[str, Any]:
        return self._handle(
            self.client.post(
                "/api/v1/accounts/register",
                json={
                    "national_id": national_id,
                    "phone_number": phone_number,
                    "email": email,
                    "role": role,
                },
            )
        )

    def get_wallet(self, wallet_id: str) -> Dict[str, Any]:
        return self._handle(self.client.get(f"/api/v1/wallets/{wallet_id}"))

    def top_up(
        self, wallet_id: str, amount: str, reference: Optional[str] = None
    ) -> Dict[str, Any]:
        ref = reference or f"CLI-TOP-{uuid.uuid4().hex[:8].upper()}"
        return self._handle(
            self.client.post(
                f"/api/v1/wallets/{wallet_id}/top-up",
                json={"amount": amount, "transaction_reference": ref, "description": "CLI Top-Up"},
            )
        )

    def list_billers(self) -> Any:
        return self._handle(self.client.get("/api/v1/billers"))

    def fee_preview(
        self, biller_service_id: str, amount: str, is_agent: bool = False
    ) -> Dict[str, Any]:
        return self._handle(
            self.client.post(
                "/api/v1/payments/fee-preview",
                json={
                    "biller_service_id": biller_service_id,
                    "amount": amount,
                    "is_agent": is_agent,
                },
            )
        )

    def pay_bill(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: str,
        idempotency_key: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        key = idempotency_key or str(uuid.uuid4())
        payload: Dict[str, Any] = {
            "customer_id": customer_id,
            "biller_service_id": biller_service_id,
            "bill_reference": bill_reference,
            "bill_amount": bill_amount,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        return self._handle(
            self.client.post(
                "/api/v1/payments",
                json=payload,
                headers={"Idempotency-Key": key},
            )
        )

    def payment_status(self, payment_id: str) -> Dict[str, Any]:
        return self._handle(self.client.get(f"/api/v1/support/payments/{payment_id}"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PayLink Wallet & Bill-Payment CLI Client")
    parser.add_argument("--base-url", default="http://localhost:8000", help="PayLink API base URL")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Check API health")

    reg = sub.add_parser("register", help="Register a customer or agent account")
    reg.add_argument("--national-id", required=True)
    reg.add_argument("--phone", required=True)
    reg.add_argument("--email", required=True)
    reg.add_argument("--role", default="CUSTOMER")

    wal = sub.add_parser("wallet", help="View wallet balance")
    wal.add_argument("--wallet-id", required=True)

    top = sub.add_parser("topup", help="Top up a wallet")
    top.add_argument("--wallet-id", required=True)
    top.add_argument("--amount", required=True)
    top.add_argument("--ref", default=None)

    sub.add_parser("billers", help="List active billers and services")

    prev = sub.add_parser("fee-preview", help="Preview fee and total for a bill")
    prev.add_argument("--service-id", required=True)
    prev.add_argument("--amount", required=True)
    prev.add_argument("--agent", action="store_true")

    pay = sub.add_parser("pay", help="Pay a utility bill")
    pay.add_argument("--customer-id", required=True)
    pay.add_argument("--service-id", required=True)
    pay.add_argument("--bill-ref", required=True)
    pay.add_argument("--amount", required=True)
    pay.add_argument("--idempotency-key", default=None)
    pay.add_argument("--agent-id", default=None)

    st = sub.add_parser("status", help="Inspect payment status and transition history")
    st.add_argument("--payment-id", required=True)

    sub.add_parser("interactive", help="Run interactive demo menu")
    return parser


def run_interactive(cli: PayLinkCLI) -> None:
    print("=== PayLink Interactive CLI ===")
    while True:
        print(
            "\n1) Health  2) Register  3) Top-Up  4) Billers  5) Fee Preview  6) Pay Bill  7) Status  0) Exit"
        )
        choice = input("Select option: ").strip()
        try:
            if choice == "0":
                break
            if choice == "1":
                print(json.dumps(cli.health(), indent=2))
            elif choice == "2":
                res = cli.register(
                    input("National ID: ").strip(),
                    input("Phone: ").strip(),
                    input("Email: ").strip(),
                    input("Role (CUSTOMER/AGENT) [CUSTOMER]: ").strip() or "CUSTOMER",
                )
                print(json.dumps(res, indent=2))
            elif choice == "3":
                res = cli.top_up(input("Wallet ID: ").strip(), input("Amount (EGP): ").strip())
                print(json.dumps(res, indent=2))
            elif choice == "4":
                print(json.dumps(cli.list_billers(), indent=2))
            elif choice == "5":
                res = cli.fee_preview(
                    input("Service ID: ").strip(), input("Amount (EGP): ").strip()
                )
                print(json.dumps(res, indent=2))
            elif choice == "6":
                res = cli.pay_bill(
                    input("Customer ID: ").strip(),
                    input("Service ID: ").strip(),
                    input("Bill Reference: ").strip(),
                    input("Amount (EGP): ").strip(),
                )
                print(json.dumps(res, indent=2))
            elif choice == "7":
                print(json.dumps(cli.payment_status(input("Payment ID: ").strip()), indent=2))
            else:
                print("Invalid option.")
        except Exception as exc:
            print(f"Error: {exc}")


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cli = PayLinkCLI(base_url=args.base_url)
    try:
        if args.command == "interactive":
            run_interactive(cli)
            return 0

        handlers = {
            "health": lambda: cli.health(),
            "register": lambda: cli.register(args.national_id, args.phone, args.email, args.role),
            "wallet": lambda: cli.get_wallet(args.wallet_id),
            "topup": lambda: cli.top_up(args.wallet_id, args.amount, args.ref),
            "billers": lambda: cli.list_billers(),
            "fee-preview": lambda: cli.fee_preview(args.service_id, args.amount, args.agent),
            "pay": lambda: cli.pay_bill(
                args.customer_id,
                args.service_id,
                args.bill_ref,
                args.amount,
                args.idempotency_key,
                args.agent_id,
            ),
            "status": lambda: cli.payment_status(args.payment_id),
        }
        result = handlers[args.command]()
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
