# Design Pattern Implementation Map

This document maps the five pattern groups in the project design to the current source code. It distinguishes implemented behavior from design-level representations that still need instructor/team confirmation.

| Pattern group | Implementation | Evidence / scope |
|---|---|---|
| Adapter and Factory | `BillerAdapter`, `BillerAdapterFactory`, and the ElectroCo, AquaCo, and TopUpNet adapters | Provider-specific protocol handling is kept behind the common biller adapter interface. |
| Strategy | `FeeStrategy` and its concrete fee strategies | Fee calculation selects a strategy for fixed, percentage, tiered, or promotional fees. |
| State | `PaymentStateMachine`, `PaymentStatus`, and `VALID_TRANSITIONS` | Payment transitions are validated against an explicit transition table. The current implementation is a map-based state machine; it does not use a separate polymorphic class for each state. Confirm whether this form satisfies the course's State-pattern rubric. |
| Chain of Responsibility | `FraudCheckHandler` and the concrete fraud handlers | Fraud checks are linked and evaluated through the handler chain. |
| Observer and Command | `PaymentEventSubject`, `PaymentObserver`, `OutboxEventObserver`, and `RetryPaymentCommand` | Payment event recording notifies observers; the outbox observer adds the event to the same SQLAlchemy transaction. The command encapsulates a biller status inquiry and never resubmits the payment. |

## Transaction and payment-safety boundaries

The Observer implementation does not publish directly to RabbitMQ. It only adds an `OutboxEvent` to the caller's active database session. The existing transaction boundary remains responsible for committing or rolling back both the payment change and its outbox event together.

`RetryPaymentCommand.execute()` calls the adapter's `get_payment_status()` method only. It does not call `submit_payment()`. This distinction is intentional: an uncertain payment must be reconciled by querying the existing biller transaction, not by creating another charge.

## Tests

- `Test/test_payment_patterns.py` verifies observer notification, transactional outbox event creation, and that a status command does not resubmit a payment.
- `Test/test_status_inquiry.py` verifies the unknown-payment status inquiry and 1/5/15-minute retry schedule.
- `Test/test_notification_delivery.py` verifies the initial notification attempt and up to three retries.

These tests do not replace a full SQL Server + RabbitMQ Compose deployment check.

## Pattern notes

For each pattern: the problem, the code before, the AI prompt and answer, a critique, and the final code. Prompts are recorded in [the prompt log](../prompt-log.md). The critiques below were drafted with AI from the current code; the team should review and adjust them.

### Adapter and Factory

- **Problem:** three billers use different protocols, and the payment flow must not depend on any of them.
- **Before:** the orchestrator confirmed every payment itself without calling a biller:

```python
payment.biller_transaction_id = f"EXT-{uuid.uuid4().hex[:8].upper()}"
self._record_transition(payment, sm, PaymentStatus.COMPLETED, "BILLER_CONFIRMED", "Biller confirmed payment")
```

- **AI prompt and answer:** BILLER-P01 (adapters) and BILLER-P05 (factory and wiring).
- **Critique:** the first answer to BILLER-P05 went beyond the requested scope and was cut back. The factory is a registry filled at import time, so a new biller still needs one `register` line.
- **Final code:** `app/modules/biller_integration/`.

### Strategy

- **Problem:** fees are fixed, percentage, tiered or free during a promotion, depending on the biller service.
- **Before:** no earlier version exists in Git; the fee module was written with the pattern.
- **AI prompt and answer:** PROD-P02.
- **Critique:** `TieredFeeStrategy` returns a zero fee when no tier matches, which hides a configuration mistake. Default fee values are written in code although the brief asks for configuration.
- **Final code:** `app/modules/fees_commissions/`.

### State

- **Problem:** a payment may only follow the transitions of the brief's life cycle.
- **Before:** no earlier version of the state machine was compared.
- **AI prompt and answer:** PROD-P02; no prompt specific to this pattern is recorded.
- **Critique:** a transition table is short and easy to test, but it is not the polymorphic State pattern. `approve_manual_refund` bypasses the table.
- **Final code:** `app/modules/payment_processing/state_machine.py`.

### Chain of Responsibility

- **Problem:** several independent fraud rules must run in order and stop at the first failure.
- **Before:** no earlier version exists in Git; the fraud module was written with the pattern.
- **AI prompt and answer:** PROD-P02.
- **Critique:** the service loads recent payments with a fixed 60-second window, so changing `velocity_window_seconds` to a larger value alone would not work.
- **Final code:** `app/modules/fraud_checks/`.

### Observer

- **Problem:** settlement should announce a payment event without knowing who handles it.
- **Before:**

```python
db.add(OutboxEvent(aggregate_id=payment.id, event_type=event_type, payload_json=json.dumps(payload)))
```

- **AI prompt and answer:** PAT-P01.
- **Critique:** there is one observer and the subject is a module-level object, so the indirection has little value until a second observer exists.
- **Final code:** `app/modules/payment_processing/observers.py`.

### Command

- **Problem:** a status inquiry for an uncertain payment must be a single operation that can never resubmit.
- **Before:**

```python
result = asyncio.run(adapter.get_payment_status(payment_id))
```

- **AI prompt and answer:** PAT-P01.
- **Critique:** this is a thin wrapper; the command is not queued or stored, and the name `RetryPaymentCommand` suggests a resubmission that never happens.
- **Final code:** `app/modules/payment_processing/commands.py`.
