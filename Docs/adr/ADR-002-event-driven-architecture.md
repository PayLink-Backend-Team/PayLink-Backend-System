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

We decided to adopt **RabbitMQ** as the message broker for PayLink's event-driven architecture.

RabbitMQ will use a durable Topic Exchange named:

`paylink.events`

The system will publish events using routing keys to direct messages to the appropriate queues.

The main consumers are:

**1. Reconciliation Worker**

Responsible for consuming payment events that require status verification and reconciliation.

**2. Notification Worker**

Responsible for consuming notification requests and delivering SMS or Push notifications.

We will also adopt the **Transactional Outbox Pattern** to ensure that business events are stored in SQL Server within the same database transaction as the associated business operation.

A dedicated Outbox Publisher will retrieve pending events and publish them to RabbitMQ.

For notification delivery, the worker will perform an initial attempt followed by up to three retries. If all attempts fail, the notification will be marked as `UNDELIVERED`.

Messages will use persistent delivery, publisher confirmations, and manual consumer acknowledgements.

Consumers must handle duplicate event delivery safely.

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