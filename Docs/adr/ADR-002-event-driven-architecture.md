# ADR-002: Adopt RabbitMQ for Event-Driven Communication

**Status:** Accepted  
**Date:** December 11, 2026

## Context

PayLink requires several background operations that should not execute synchronously within the main payment request.

These operations include:

- Payment reconciliation.
- Customer notifications through SMS and Push.
- Retrying failed notification deliveries.
- Processing payment-related events.

Executing these operations directly inside the Payment Service would increase request processing time and couple independent system components.

The system therefore requires asynchronous communication and independent background workers.

## Decision

We decided to adopt **RabbitMQ** for asynchronous communication in PayLink.

RabbitMQ uses a durable Topic Exchange named:

`paylink.events`

Payment lifecycle events are stored in the SQL Server `outbox_events` table in the same transaction as the corresponding payment change. The event worker publishes committed records with publisher confirms and persistent delivery.

The durable queues are:

- `paylink.notifications` for `payment.completed` and `payment.failed`.
- `paylink.reconciliation` for `payment.unknown`.

The reconciliation worker consumes the reconciliation queue, performs an immediate status inquiry, and schedules further inquiries after 1, 5, and 15 minutes. It must never resubmit an uncertain payment.

### Notification delivery hand-off

The current implementation uses two stages:

1. The event worker consumes `paylink.notifications` and creates idempotent `PENDING` SMS and PUSH records in SQL Server. It acknowledges the RabbitMQ message only after the database transaction succeeds.
2. The notification delivery worker polls the notification table and calls the provider adapter. It performs one initial attempt and up to three retries; exhausted records become `UNDELIVERED`.

This SQL-backed hand-off deliberately separates durable event consumption from provider delivery retries. Therefore, the notification delivery worker is a database poller rather than a direct RabbitMQ consumer. The current `LoggingProvider` is a local stand-in, not a production SMS or push integration.

Consumers and outbox publishing must be idempotent because RabbitMQ delivery is at least once. The Observer-based payment event subject delegates outbox persistence to an `OutboxEventObserver` within the active payment transaction.

## Consequences

### Positive Consequences

- Payment processing becomes decoupled from background operations.
- Reconciliation and notification processing can scale independently.
- RabbitMQ provides message routing and acknowledgement mechanisms.
- Failed notification deliveries can be retried without blocking payment requests.
- The Transactional Outbox Pattern reduces the risk of losing events between SQL Server and RabbitMQ.
- Durable queues and persistent messages improve message availability.

### Negative Consequences

- RabbitMQ introduces additional infrastructure and operational complexity.
- The system requires separate worker processes.
- At-least-once message delivery can result in duplicate events.
- Outbox publishing and consumer processing require idempotency controls.
- Background failures require monitoring and operational recovery procedures.

## Alternatives Considered

**1. Synchronous Processing**

Executing reconciliation and notifications directly inside the API request was rejected because it increases response latency and couples independent operations.

**2. Redis**

Redis was considered as an alternative message broker.

RabbitMQ was selected because its routing, acknowledgement, and message delivery capabilities better match the requirements of this system.

## Implementation Notes

The architecture introduces:

- RabbitMQ Topic Exchange: `paylink.events`
- Notification Queue: `paylink.notifications`
- Reconciliation Queue: `paylink.reconciliation`
- SQL Server Outbox Table: `outbox_events`
- Outbox Publisher Worker
- Notification Worker
- Reconciliation Worker

Notification delivery retries follow the policy of one initial attempt and up to three additional attempts.