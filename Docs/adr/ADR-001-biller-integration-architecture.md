# ADR-001: Standardize External Biller Integration Using the Adapter Pattern

**Status:** Accepted  
**Date:** December 11, 2026

## Context

PayLink integrates with multiple external billers that expose different communication protocols and response formats.

The supported billers have different integration requirements:

- **ElectroCo:** REST API using JSON.
- **AquaCo:** SOAP API using XML.
- **TopUpNet:** Asynchronous REST API using JSON and callbacks.

Implementing provider-specific communication logic directly inside the Payment Processing module would tightly couple the payment workflow to individual biller implementations.

This would make the system harder to maintain and extend when additional billers are introduced.

## Decision

We decided to use the **Adapter Pattern** to standardize communication with external billers.

Each biller will have an independent adapter responsible for translating PayLink's internal requests into the provider-specific protocol.

The adapters implement a shared payment interface that provides:

- `submit_payment()`: Submit a payment request.
- `check_payment_status()`: Retrieve the status of an existing payment.

Billers that support bill inquiry will additionally implement:

- `inquire_bill()`: Retrieve bill information.

A central adapter selection mechanism will determine the appropriate adapter based on the biller code.

## Consequences

### Positive Consequences

- The Payment Processing module remains independent of external API protocols.
- Each adapter encapsulates provider-specific communication logic.
- New billers can be integrated without redesigning the payment workflow.
- Provider-specific errors and responses can be mapped to standardized internal payment statuses.
- Individual adapters can be tested independently.

### Negative Consequences

- Each biller requires a separate adapter implementation.
- Maintaining multiple protocol integrations increases development and testing effort.
- Changes in external provider APIs may require modifications to the corresponding adapter.

## Alternatives Considered

**1. Direct API Integration**

Implementing HTTP and SOAP requests directly inside the Payment Service was rejected because it would introduce tight coupling between business logic and external providers.

**2. Single Generic Integration Module**

Using one generic integration implementation for all providers was rejected because the providers have different protocols, request formats, and processing behaviors.

## Implementation Notes

The architecture introduces:

- `BaseBillerAdapter`
- `BaseBillInquiryAdapter`
- `ElectroCoAdapter`
- `AquaCoAdapter`
- `TopUpNetAdapter`

The Payment Orchestrator selects the appropriate adapter and processes the standardized response.