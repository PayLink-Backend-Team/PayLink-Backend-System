# ElectroCo API v2 Change

The project brief names the three changes (field names, piasters, signed requests) but gives no exact contract, so the team-side contract below is implemented by both the adapter and the mock.

## Contract

| v1 | v2 |
|---|---|
| `/api/v1/...` | `/api/v2/...` |
| `meter_number` | `meterId` |
| `payment_reference` | `transactionRef` |
| `amount` (EGP) | `amountPiasters` (integer) |
| `amount_due` (EGP) | `amountDuePiasters` (integer) |
| `status` | `state` (payments), `billStatus` (bills) |
| `provider_reference` | `providerRef` |

Every bill and payment request carries `X-Timestamp` (Unix seconds, 300 s tolerance) and `X-Signature`: hex HMAC-SHA256 with `ELECTROCO_HMAC_SECRET` over `METHOD`, path, timestamp and body joined by newlines. `/health` is not signed.

## Files changed

| File | Change |
|---|---|
| `app/modules/biller_integration/adapters/electroco.py` | v2 paths, fields and signing |
| `app/modules/biller_integration/adapters/electroco_signing.py` | New: signing and piaster conversion |
| `mocks/electroco/main.py` | v2 contract and signature check |
| `app/core/config.py`, `docker-compose.override.yml` | Shared secret setting |
| `Test/test_electroco_v2.py`, `Test/test_biller_adapters.py` | v2 tests |

Payment processing, wallets, fees, fraud checks, notifications, reconciliation and the other billers are unchanged.
