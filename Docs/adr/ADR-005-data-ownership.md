# ADR-005: One Database with Module Ownership of Tables

**Status:** Proposed  
**Date:** December 16, 2026

## Context

Payments touch wallets, ledger entries, holds and payment records together. The team needs a clear owner for each table without losing atomic money operations.

## Decision

All processes use one SQL Server database. Each table has an owning module:

| Tables | Owner |
|---|---|
| `accounts`, `wallets`, `ledger_entries`, `holds` | Accounts and Wallet |
| `billers`, `biller_services`, `fee_configurations`, `fee_tiers` | Biller Catalog |
| `payments`, `payment_status_history`, `outbox_events` | Payment Processing |
| `biller_callbacks` | Biller Integration |
| `notifications` | Notifications |
| `settlement_files`, `reconciliation_discrepancies` | Reconciliation |
| `system_configurations`, `audit_logs` | Shared |

Known exceptions in the current code: fraud checks and payment settlement update daily limit and block fields on `accounts`; the status inquiry service updates `payments.retry_count`; the event worker inserts `notifications` rows.

## Alternatives Considered

| Option | For | Against |
|---|---|---|
| One database, owned tables (chosen) | Atomic money operations, simple to deploy | Ownership is a convention that the database does not enforce |
| Schema per module | Clearer boundaries and permissions | Migration work and cross-schema transactions |
| Database per service | Strong isolation | Needs sagas for money, too costly for this project |

## Consequences

Splitting a module into a service later requires removing the exceptions above first.
