# ADR-003: Handle Uncertain Payment Outcomes Through Reconciliation

**Status:** Accepted  
**Date:** December 11, 2026

## Context

External biller integrations may experience network timeouts, unexpected server errors, or asynchronous processing.

In these situations, PayLink may not receive a definitive payment result even though the external biller might have successfully processed the transaction.

Automatically resubmitting the payment could result in duplicate charges.

Similarly, releasing wallet funds immediately after an uncertain response could create financial inconsistencies if the biller has actually completed the payment.

PayLink therefore requires a mechanism to handle uncertain payment outcomes safely.

## Decision

We decided to introduce an explicit `UNKNOWN` payment state and a background reconciliation mechanism.

When the biller response is uncertain:

1. The payment will transition to `UNKNOWN`.
2. The wallet funds will remain held.
3. A reconciliation event will be generated.
4. The Reconciliation Worker will query the existing payment status through the appropriate biller adapter.

The system will not resubmit the original payment simply because its response was uncertain.

### Retry Policy

For unresolved payments, the reconciliation process will follow this schedule:

| Attempt | Delay |
|---|---|
| Initial inquiry | Immediately |
| Retry 1 | 1 minute |
| Retry 2 | 5 minutes |
| Retry 3 | 15 minutes |

After exhausting the configured attempts, the payment remains `UNKNOWN` and requires further reconciliation or operational investigation.

### Asynchronous Biller Responses

For billers such as TopUpNet, which return an asynchronous acceptance response:

- The payment remains `SENT_TO_BILLER`.
- The system waits for the provider callback.
- The callback is validated against the original payment.
- Duplicate callbacks are ignored using a unique callback reference.
- If the callback is delayed or unavailable, reconciliation can query the provider's payment status.

### Payment Settlement Rules

The wallet is settled according to the definitive provider outcome:

**COMPLETED**

- Capture the held wallet funds.
- Update the payment status.
- Record the payment status transition.

**FAILED**

- Release the held wallet funds.
- Update the payment status.
- Record the payment status transition.

**UNKNOWN**

- Keep wallet funds held.
- Continue reconciliation according to the retry policy.

## Consequences

### Positive Consequences

- Reduces the risk of duplicate biller charges.
- Prevents premature release of funds when payment outcomes are uncertain.
- Supports synchronous and asynchronous biller integrations.
- Separates payment submission from payment status verification.
- Improves payment traceability through status history and reconciliation events.

### Negative Consequences

- Uncertain payments may temporarily lock customer funds.
- Reconciliation introduces additional background processing.
- Biller status inquiry endpoints must be available and reliable.
- Payments that remain unresolved after retries require operational investigation.

## Alternatives Considered

**1. Automatically Resubmit Uncertain Payments**

Rejected because the external biller may already have processed the original request, potentially resulting in duplicate charges.

**2. Immediately Release Held Funds on Timeout**

Rejected because a successful external payment may have occurred despite the missing response, creating a financial inconsistency.

**3. Mark All Requests as Completed After Submission**

Rejected because submission does not necessarily indicate successful biller settlement, particularly for asynchronous providers.

## Implementation Notes

The design relies on:

- Explicit payment states and state transitions.
- Biller adapter status inquiry methods.
- RabbitMQ reconciliation events.
- Delayed reconciliation retries.
- TopUpNet callback processing.
- Callback deduplication.
- Wallet hold, capture, and release operations.
- Payment status history.