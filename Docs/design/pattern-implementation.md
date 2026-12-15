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
