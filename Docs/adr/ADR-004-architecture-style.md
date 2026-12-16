# ADR-004: Modular Monolith with Event-Driven Background Workers

**Status:** Proposed  
**Date:** December 16, 2026

## Context

PayLink must keep money operations correct, stay easy to extend with new billers, and keep slow background work out of the payment request. The team is small and the deadline is short.

## Decision

The API stays a modular monolith with one package per module. Notifications and reconciliation inquiries run in separate worker processes, fed through the transactional outbox and RabbitMQ (ADR-002, ADR-003).

## Alternatives Considered

| Option | For | Against |
|---|---|---|
| Synchronous monolith | Simplest to run and debug | A slow SMS or biller delays the payment request |
| Microservices | Independent scaling and deployment | Distributed money transactions, more infrastructure than the team can operate |
| Modular monolith with workers (chosen) | Local transactions for money, background work isolated | Several processes to monitor, at-least-once delivery |

## Consequences

- Wallet, payment and outbox changes commit in one database transaction.
- The API can accept payments while RabbitMQ is down; events wait in the outbox.
- All processes share one code base and database, so they are released together.
- The settlement CSV upload is still synchronous inside the API.
