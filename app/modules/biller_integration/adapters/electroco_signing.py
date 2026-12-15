"""ElectroCo v2 wire rules: HMAC-SHA256 request signing and piaster amounts."""

import hashlib
import hmac
import time
from decimal import Decimal

import httpx


def to_piasters(amount: Decimal) -> int:
    piasters = amount * 100
    if piasters != piasters.to_integral_value():
        raise ValueError(f"Amount {amount} has fractions of a piaster")
    return int(piasters)


def from_piasters(piasters: int) -> Decimal:
    return (Decimal(piasters) / 100).quantize(Decimal("0.01"))


class ElectroCoSigner(httpx.Auth):
    """Signs METHOD, path, timestamp and body, one per line."""

    requires_request_body = True

    def __init__(self, secret: str):
        self.secret = secret.encode()

    def auth_flow(self, request):
        timestamp = str(int(time.time()))
        message = b"\n".join(
            [request.method.encode(), request.url.raw_path, timestamp.encode(), request.content]
        )
        request.headers["X-Timestamp"] = timestamp
        request.headers["X-Signature"] = hmac.new(self.secret, message, hashlib.sha256).hexdigest()
        yield request
