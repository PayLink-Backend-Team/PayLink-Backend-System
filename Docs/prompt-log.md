# AI Prompt Log

This log documents interactions with AI tools throughout Phase 1 (Requirements, Design, and DevOps), fulfilling the course requirement for structured prompting and critical evaluation of AI-generated output.

---
| Date | Author | Stage | Tool and Model | Prompt Reference | Summary of Answer | Verdict and Why |
|---|---|---|---|---|---|---|
| 2026-11-22 | Marina | Requirements | ChatGPT – GPT-6 | REQ-P01 | Generated an initial requirements document covering functional requirements, user stories, acceptance criteria, NFRs, and ambiguities. | Accepted – Provided a useful starting point, but required further refinement to address missing details and decisions to the ambiguities. |
| **2026-11-20** | Hady | Design | Claude 3.5 Sonnet | DES-P01 | Generated a Mermaid Use-Case diagram mapping stakeholders ST-01 through ST-07 to functional requirements FR-01 through FR-28. | **Fixed** – AI included a conflicting dispute refund case that violated the terminal Completed state, and missed the automated Scheduler. Fixed by removing the conflicting dispute use case to strictly adhere to Section 2.5 FSM, adding Scheduler ST-07, and adding explicit includes for Inquiry and Fraud checks. |
| **2026-11-21** | Hady | Design | ChatGPT – GPT-6 | DES-P02 | Generated a domain class diagram for PayLink showing Account, Wallet, Payment, and Biller entities with attributes and methods. | **Fixed** – AI generated 1:N Account-Wallet, used floating point types for currency, lacked temporal tracking for 10-minute temporary blocks, and omitted the 5 design patterns. Fixed by enforcing 1:1 Account-Wallet, exact Decimal types, adding `blocked_until: DateTime`, and explicitly modeling all 5 Design Patterns. |
| **2026-11-21** | Hady | Design | Claude 3.5 Sonnet | DES-P03 | Generated a Mermaid sequence diagram for refunding a rejected water bill payment with AquaCo (SOAP/XML). | **Fixed** – AI output had syntax errors (semicolons in notes), skipped the intermediate `FUNDS_HELD` state, and added an invalid CREDIT ledger entry on hold release. Fixed by eliminating syntax errors, enforcing strict Section 2.5 lifecycle (`Initiated` &rarr; `FundsHeld` &rarr; `SentToBiller` &rarr; `Failed` &rarr; `Refunded`), and restoring balance via hold status `RELEASED` with zero phantom credits. |
| **2026-11-22** | Hady | Design | Google Gemini (Gemini 2.0) | DES-P04 | Generated a Mermaid sequence diagram for paying an electricity bill with ElectroCo (REST/JSON) with fee calculation, hold, and double-entry ledger. | **Fixed** – AI had client send the fee, missed the bill inquiry step, omitted Hard Case 4 rejection, and created an unbalanced ledger when no agent was present. Fixed by dividing into Stage A (Inquiry & server fee calculation) and Stage B (Execution), adding Hard Case 4 rejection branch (`REJECTED`), and implementing an alt/else double-entry ledger that balances to 352.50 EGP for both direct and agent-assisted payments. |
| **2026-11-22** | Hady | Design | Claude 3.5 Sonnet | DES-P05 | Generated a database ERD in Mermaid covering all 8 Hard Cases with at least 10 tables. | **Fixed** – AI omitted webhook deduplication, lacked line-by-line reconciliation, used mandatory constraints for system accounts, had incorrect mandatory agent cardinality, and lacked temporary block duration. Fixed by adding `BILLER_CALLBACKS` (Hard Case 6), `RECONCILIATION_DISCREPANCIES` (Hard Case 7), `SYSTEM_CONFIGURATIONS` (FR-24), `FEE_TIERS` (tiered pricing), renaming to `SETTLEMENT_FILES`, adding `blocked_until`, making system credentials nullable, and correcting nullable relationships to `|o--o{`. |
| **2026-11-23** | Hady | Design | Google Gemini (Antigravity) | DES-P06 | Generated a Mermaid state diagram (stateDiagram-v2) for the complete bill payment lifecycle enforcing Section 2.5 finite state machine transitions. | **Fixed** – AI initially allowed automatic refunds from the Unknown state upon timeout. Fixed by enforcing strict Section 2.5 rules: Unknown requires retry queries or settlement reconciliation, and automatic refunds from Unknown are strictly prohibited (funds remain safely held). |
| 2026-11-23 | Mohamed Salah | DevOps Planning | ChatGPT – GPT-6 | DEV-P01 | Analyzed the Phase 1 assignment requirements and generated a prioritized implementation plan for the DevOps responsibilities, including Docker, SQL Server, testing, CI/CD, and repository workflow. | Accepted – Provided a clear implementation sequence based on the assignment brief and separated Phase 1 deliverables from Phase 2 implementation tasks. |
| 2026-11-23 | Mohamed Salah | DevOps | ChatGPT – GPT-6 | DEV-P02 | Generated a minimal FastAPI application with a health-check endpoint, project dependencies, and an automated test using Pytest and TestClient. | Accepted – Provided a working application foundation. Ruff identified an import-formatting issue in the test file, which was corrected before proceeding. |
| 2026-11-23 | Mohamed Salah | DevOps | ChatGPT – GPT-6 | DEV-P03 | Designed the Docker environment for FastAPI and Microsoft SQL Server 2025 using Dockerfile and Docker Compose, including persistent storage, health checks, and non-root execution. | Accepted – The Docker image built successfully, SQL Server became healthy, and the FastAPI container started successfully. |
| 2026-11-23 | Mohamed Salah | DevOps / Security | ChatGPT – GPT-6 | DEV-P04 | Reviewed Dockerfile security warnings and Docker Scout vulnerability findings, then evaluated base-image updates, package upgrades, and non-root execution. | Fixed – The initial recommendation suggested that updating the base image and system packages would address the vulnerability findings. Docker Scout still reported 14 high vulnerabilities in the selected base image. The assessment was corrected to distinguish fixable vulnerabilities from those without an available fix and to require scanning the final application image before claiming remediation. |
| 2026-11-23 | Mohamed Salah | DevOps / CI-CD | ChatGPT – GPT-6 | DEV-P05 | Generated a GitHub Actions CI workflow to install Python dependencies, run Ruff linting, execute Pytest, and build the Docker image on repository updates. | Accepted – The workflow was created with separate quality-checking steps. Local linting, testing, and Docker build checks passed. The initial remote GitHub Actions run had not completed when this entry was written. |
| **2026-12-09** | Hady | Phase 2 – Product & Core DB (TDD) | Google Gemini (Antigravity) | PROD-P01 | Generated the 16-table SQLAlchemy ERD models, Alembic initial migration, and `accounts_wallet` module with 7 endpoints following Red-Green-Refactor TDD. | **Fixed** – `pytest` initially lacked a local `pyproject.toml` inside `PayLink-Backend-System`, and `app/main.py` needed to preserve `{"status": "healthy"}` on `GET /health` for `Test/test_main.py`. Added `pyproject.toml` with `pythonpath = ["."]` and kept the `/health` contract intact (95.48% coverage). |
| **2026-12-09** | Hady | Phase 2 – Endpoints, Fraud & Patterns (TDD) | Google Gemini (Antigravity) | PROD-P02 | Implemented Biller Catalog, Admin runtime config & daily reports, Support ops, Fees Strategy, Fraud Chain (with Velocity rule), Payment State Machine, Concurrency Lock, and CSV Reconciliation (25 REST endpoints total). | **Fixed** – In the initial AI implementation of `FraudService.validate_payment`, the velocity query counted recent `payments` rows *after* inserting the current `INITIATED` payment without excluding `current_payment_id`, causing the 5th payment to be rejected instead of the 6th. Fixed by filtering `Payment.id != current_payment_id`; all 17 tests pass (88.07% coverage). |
| 12/12/2026 | Marina | Phase 2 – Quality & DevOps | ChatGPT – GPT-6 | DEV-P06 – CI Workflow | Generated and configured the GitHub Actions CI workflow to run linting, automated tests, coverage measurement, and Docker image build validation. | Fixed – Coverage initially included the entire application, reducing the focus on domain logic. Fixed by targeting only the modules containing core business logic. Ruff and the full test suite passed. |
| 12/12/2026 | Marina | Phase 2 – Quality & DevOps | ChatGPT – GPT-6 | DEV-P07 – Dockerfile | Generated and reviewed the backend Dockerfile based on the existing repository structure, dependencies, and containerization requirements. | Fixed – Refined the Dockerfile to align with the actual project structure and containerization requirements. |
| 12/12/2026 | Marina | Phase 2 – Quality & DevOps | ChatGPT – GPT-6 | DEV-P08 – Docker Compose | Generated and configured Docker Compose for the PayLink services, including service dependencies, networking, environment configuration, and health checks. | Fixed – Added `GET /health` to the callback receiver and configured the Compose health check to target it. Rebuilt the receiver and verified HTTP 200 and healthy status. |
| 2026-12-13 | Mohamed Salah | Phase 1 – Mock Biller Development | ChatGPT – GPT-6 | MOCK-P01 | Generated a standalone AquaCo mock water biller (SOAP/XML) with bill inquiry, payment, success and rejection scenarios, health check, requirements file, and Dockerfile. | Accepted – Implemented SOAP/XML bill inquiry and payment operations, returned SOAP Faults for invalid requests and rejected payments, and protected payment references against duplicate use. The service also includes a health endpoint, its own requirements file, and a non-root Docker image. |
| 2026-12-13 | Mohamed Salah | Phase 1 – Mock Biller Development | ChatGPT – GPT-6 | MOCK-P02 | Generated a standalone ElectroCo mock electricity biller (REST/JSON) with bill inquiry, payment, success and rejection scenarios, health check, requirements file, and Dockerfile. | Accepted – Implemented REST/JSON bill inquiry and payment operations with validation for missing bills, mismatched amounts, and already-paid bills. The mock also prevents duplicate payment references, supports a delayed-response scenario for timeout testing, and includes a health endpoint and Docker image. |
| 2026-12-13 | Mohamed Salah | Phase 1 – Mock Biller Development | ChatGPT – GPT-6 | MOCK-P03 | Generated a standalone TopUpNet mock provider with asynchronous top-up processing, callback notifications, a separate callback receiver, health checks, and Dockerfiles. | Fixed – The provider correctly returned an initial accepted response and processed the final success or failure result asynchronously. The separate callback receiver initially lacked a health endpoint; `GET /health` was added later, and its availability is now checked by the Docker Compose health check. |
| 2026-12-13 | Mohamed Salah | Phase 1 – Architecture Decision Records | ChatGPT – GPT-6 | ADR-P01 | Drafted ADR-001 on biller integration architecture, using adapters behind a common interface to isolate provider-specific protocols from core payment logic. | Fixed – The initial ADR used adapter interface and status-method names that did not match the implementation. Updated the document to use the repository's actual adapter abstractions and `get_payment_status()`, keeping the decision aligned with the implemented integration. |
| 2026-12-13 | Mohamed Salah | Phase 1 – Architecture Decision Records | ChatGPT – GPT-6 | ADR-P02 | Drafted ADR-002 on event-driven architecture for callbacks, notifications, retries, and background processing, including alternatives and trade-offs. | Fixed – The initial ADR described notification delivery as a direct RabbitMQ consumer. Updated it to match the implemented two-stage flow: the event worker persists idempotent `PENDING` notification records in SQL Server, and a separate delivery worker polls those records and handles retries until delivery or `UNDELIVERED`. |
| 2026-12-13 | Mohamed Salah | Phase 1 – Architecture Decision Records | ChatGPT – GPT-6 | ADR-P03 | Drafted ADR-003 on payment reconciliation and reliability, covering unknown outcomes, idempotency, settlement files, and safe holding of customer funds. | Accepted – Clearly defines the `UNKNOWN` state, keeps customer funds held until the biller outcome is conclusive, and avoids resubmitting uncertain payments. It also documents the immediate and 1/5/15-minute status-inquiry schedule, callback deduplication, and the settlement rules for confirmed and failed payments. |
| 2026-12-13 | Mohamed Salah | Phase 2 – Backend Development / Biller Integration | ChatGPT – GPT-6 | BILLER-P01 | Guided the step-by-step implementation of ElectroCo, AquaCo, and TopUpNet adapters on the shared BillerAdapter interface, including error and timeout handling. | Fixed – The first ElectroCo adapter treated any successful HTTP 200 response as a confirmed payment. Corrected it to require an explicit `CONFIRMED` provider status and to classify malformed or uncertain responses as `UNKNOWN`; regression tests were added for these cases. |
| 2026-12-13 | Mohamed Salah | Phase 2 – DevOps / Biller Integration | ChatGPT – GPT-6 | BILLER-P02 | Guided the integration of the TopUpNet mock and callback receiver into Docker Compose, including networking, environment variables, health checks, and verification. | Accepted – Added TopUpNet and its callback receiver as separate Compose services, with service-name networking, the API callback URL, and health checks for both services. The existing API, database, and other mock biller services were preserved. |
| 2026-12-13 | Mohamed Salah | Phase 2 – Quality Assurance / DevOps | ChatGPT – GPT-6 | BILLER-P03 | Guided local validation of the existing CI checks: Ruff, Pytest, coverage threshold, Docker Compose configuration, and Docker image builds. | Accepted – Validated the existing quality checks without lowering the 70% coverage threshold or skipping tests. Ruff, the full Pytest suite, coverage enforcement, Docker Compose validation, and the required Docker image builds passed in the subsequent CI run. |
| 2026-12-13 | Mohamed Salah | Phase 2 – Biller Integration Review | Claude – Claude Sonnet 5.5 | BILLER-P04 | Reviewed PR #15 against the team plan and the brief. Found that the orchestrator still confirmed every payment without calling a biller, and that the factory, callback endpoint and adapter tests were missing. | Accepted – The findings were used to define the work in BILLER-P05. |
| 2026-12-13 | Mohamed Salah | Phase 2 – Biller Integration | Claude – Claude Sonnet 5.5 | BILLER-P05 | Added BillerAdapterFactory, connected the adapters to PaymentOrchestrator, added the TopUpNet callback endpoint, and wrote adapter tests and Hard Cases 2, 3, 6 and 8. | Fixed – The first attempt went beyond the requested scope (RabbitMQ, workers and notifications, which belong to a later stage). It was stopped, and only the three requested items were kept. |
| **2026-12-14** | Hady | Phase 2 – CLI Client | Google Gemini (Antigravity) | PROD-P03 | Built `cli.py` with subcommands (`health`, `register`, `wallet`, `topup`, `billers`, `fee-preview`, `pay`, `status`, `interactive`) and `Test/test_cli.py` using `httpx.MockTransport`. | **Accepted** – Matches actual API endpoints (`/api/v1/accounts/register`, `/api/v1/wallets/{id}/top-up`, `/api/v1/payments/fee-preview`, `/api/v1/payments`), supports `Idempotency-Key`, and passes Ruff and Pytest cleanly. |
| 2026-12-15 | Mohamed Salah | Phase 2 – Event-Driven Evolution | Claude – Claude Sonnet 5.5 | EVT-P01 | Added notification delivery with three retries, a reconciliation worker fed by `payment.unknown` events with the 1/5/15 minute schedule, and tests including Hard Case 5. | Fixed – Merged in PR #20. The notification delivery worker performs three retries before marking a notification UNDELIVERED; the reconciliation worker makes status-only inquiries at the 1/5/15-minute intervals for UNKNOWN payments without resubmitting them. CI and tests passed. SMS/push delivery remains a logging stand-in, and the full Docker deployment was not verified. |
| 2026-12-15 | Mohamed Salah | Phase 2 – Change Request | Claude – Claude Sonnet 5.5 | CHG-P01 | Applied ElectroCo API v2 (new field names, piasters, HMAC-signed requests) to the adapter, the mock and configuration, with tests. | Accepted – Merged in PR #21. Updated the ElectroCo v2 adapter and mock for the new field names, piaster amounts, and HMAC-SHA256 request signing; the mock verifies the timestamp and signature, and adapter tests pass against it. The official v2 contract was not provided, so assumptions are documented in `Docs/electroco-v2.md`; the full Docker deployment was not verified. |
| 2026-12-16 | Mohamed Salah | Phase 2 – Design Patterns | ChatGPT – GPT-6 | PAT-P01 | Added an Observer-based transactional outbox event dispatcher and a Command object for biller status inquiries; added focused tests and corrected the architecture documentation. | Accepted – Merged in PR #20. Added the Observer-based outbox event dispatcher and the Command object for biller status inquiries, with focused tests. The CI issue caused by an unused test import was corrected in a follow-up commit, and checks passed. |
| 2026-12-16 | Mohamed Salah | Phase 2 – Architecture Documentation | Claude – Claude Sonnet 5.5 | DOC-P01 | Added notes for each design pattern, ADR-004 (architecture style), ADR-005 (data ownership), a quality analysis page, and corrected class names in ADR-001. | Accepted – Merged in PR #20. Added the pattern notes, ADR-004/ADR-005, the quality analysis, and corrected the ADR-001 class names. ADR-004 and ADR-005 remain proposed pending team agreement; performance was not measured, and settlement CSV upload remains synchronous. |

---

## Detailed Prompts

### REQ-P01 – Initial Requirements Document
Act as an experienced Requirements Engineer. Carefully analyze the PayLink project assignment brief that I provide, then help me create a complete, clear, and professionally structured requirements document for Phase 1.

Use the assignment brief as the primary source of truth. Do not invent features, business rules, constraints, or decisions that are not supported by the brief. If information is missing or unclear, identify it explicitly and label any proposed interpretation as a suggestion or assumption that requires team confirmation.

**Required document contents** 

1. **Problem Summary**
– Explain the problem PayLink is intended to solve.

2. **Stakeholders**
– Identify and briefly describe all relevant stakeholders, including:
• Customers
• Agents
• Administrators
• Support employees
• External billers
– Add other stakeholders only when they are justified by the assignment brief.

3. **Functional Requirements and User Stories**
– Write at least 25 clear, non-duplicated user stories.
– Use this format for every story: “As a [user/actor], I want [goal], so that [benefit].”
– Give every story a unique ID (US-01, US-02, etc.).
– Cover all mandatory functional requirements from FR-1 to FR-28, respecting the priorities and scope stated in the assignment.
– Map each relevant FR number to the user story or stories that address it. Include a traceability table showing FR ID, priority (if specified), and related user story IDs.

4. **Acceptance Criteria**
– Add acceptance criteria to every user story using Given / When / Then.
– Make the criteria specific, testable, and unambiguous.
– Include important success, failure, boundary, and exceptional cases where relevant to the brief.

5. **Priorities**
– Assign each user story one priority: Must, Should, or Could.
– Base priorities on the assignment brief. Do not upgrade a Should or Could requirement to Must without justification.
– Briefly explain any priority that is not obvious.

6. **Non-Functional Requirements**
– Write at least six measurable non-functional requirements.
– Cover relevant quality attributes such as performance, security, reliability, correctness, auditability, modifiability, and testability.
– Use measurable targets from the assignment brief wherever they are provided.
– For each NFR, include a unique ID, quality attribute, requirement statement, and a way to verify or measure it.
– Do not invent numerical targets. If the brief does not provide a target, propose one separately and label it as requiring team approval.

7. **Ambiguities and Open Questions**
– Identify unclear, incomplete, or potentially conflicting points in the assignment.
– For each one, explain why clarification is needed.
– Do not silently resolve ambiguity by inventing a rule.

**Output and quality requirements**
• Write in clear, professional, simple English suitable for a university software engineering project.
• Organize the document using Markdown headings, numbered sections, and tables where useful.
• Make the document detailed enough to satisfy the Phase 1 requirements, but avoid unnecessary repetition.
• Keep terminology consistent throughout the document.
• Ensure that user stories, acceptance criteria, priorities, modules, business rules, and traceability mappings agree with one another.
• List any information you need from me or my team before a decision can be finalized.

Before drafting the complete document, first review the assignment brief and identify any missing information that prevents an accurate requirements document. Then produce the requirements document based on the available information, clearly marking unresolved questions rather than stopping unnecessarily.

---

### DES-P01 – Use-Case Diagram (System Actors & Functional Scope)
Act as an experienced Software Systems Architect. Analyze the PayLink assignment brief and the finalized requirements document (`Docs/Requirements.md`), then generate a complete, rigorous Mermaid Use-Case diagram for the Phase 1 Design Pack.

Use the requirements specification and Section 2.5 of the student brief as the absolute source of truth. Do not include features or relationships that contradict the finite state machine.

**Required diagram contents**

1. **System Stakeholders & Actors**
– Accurately model all primary and secondary actors:
• `ST-01: Customer` (End consumer paying bills and viewing history)
• `ST-02: Agent` (Retail merchant paying on behalf of customers)
• `ST-03: Administrator` (System config, fee matrix, biller catalog)
• `ST-04: Support Employee` (Auditing, search, account blocking)
• `ST-05: External Biller` (Utility debt inquiry and payment settlement)
• `ST-06: Notification Gateway` (Multi-channel SMS/push delivery)
• `ST-07: Scheduler / System Cron` (Automated nightly reconciliation and retry triggers)

2. **System Boundary & Functional Use Cases**
– Enclose all core use cases inside `subgraph PayLink System`.
– Map use case nodes directly to functional requirements (`FR-01` through `FR-28`).
– Explicitly model essential use cases: Registration (FR-01), KYC Verification (FR-02), Balance Query (FR-03), Wallet Top-Up (FR-04), Biller Discovery (FR-07), Debt Inquiry (FR-08), Bill Payment (FR-09), Agent Assisted Payment & Commission (FR-17), Webhook Callback (FR-14), Unknown Payment Retry (FR-13), Fraud & Velocity Checks (FR-18/19), Payment History Search (FR-20), Account Blocking (FR-21), Financial Audit Log (FR-25), Nightly Reconciliation (FR-26), Dynamic Config Management (FR-24), and Operations Dashboard (FR-28).

3. **Strict State Machine Alignment**
– Strictly respect Section 2.5 of the brief: `Completed` is an immutable terminal state.
– Do not model post-completion dispute refund use cases that violate the state machine lifecycle.

4. **UML Relationships & Includes**
– Model payment dependencies using standard UML include semantics:
• Bill Payment (`FR-09`) must explicitly include Real-Time Bill Inquiry (`FR-08`) and Fraud Checks (`FR-18/19`).
• Agent Payment (`FR-17`) must explicitly include Customer Bill Payment (`FR-09`).
• Bill Payment must trigger Notification Dispatch (`FR-22/23`).

**Output and quality requirements**
• Generate valid, clean Mermaid code using `graph LR`.
• Avoid complex nested labels that break Mermaid parsers.
• Group related use cases logically to ensure clean visual layout in markdown viewers.

---

### DES-P02 – Domain Class Diagram & 5 Design Patterns
Act as a Senior Object-Oriented Domain Architect. Carefully review the PayLink domain model, fiduciary balance invariants, and the course design pattern requirements, then create an enterprise-grade Domain Class Diagram in Mermaid.

Follow the assignment brief's strict financial rules: balances must never be stored as unconstrained mutable numbers, floating-point arithmetic is strictly prohibited, and design patterns must be applied with concrete architectural justification.

**Required diagram contents**

1. **Core Domain Entities & Attributes**
– Model core domain classes with exact types:
• `Account`: UUID id, national_id, phone_number, email, role, verification_level, status, `blocked_until: DateTime` (nullable, recording the 10-minute velocity lockout expiration per FR-19), daily_spent_amount, and daily_limit_reset_at.
• `Wallet`: UUID id, account_id, available_balance (Decimal), held_balance (Decimal), currency. Methods for creating, releasing, and capturing holds, and recalculating balances from ledger entries.
• `LedgerEntry`: UUID id, wallet_id, payment_id (nullable), transaction_reference, direction (DEBIT/CREDIT), amount (Decimal), balance_after (Decimal), description, created_at.
• `Hold`: UUID id, wallet_id, payment_id, amount (Decimal), status (HELD, CAPTURED, RELEASED), expires_at, created_at.
• `Payment`: UUID id, idempotency_key, customer_id, agent_id (nullable), biller_service_id, bill_reference, biller_transaction_id, bill_amount (Decimal), fee_amount (Decimal), agent_commission (Decimal), total_amount (Decimal), status (PaymentStatus), retry_count.
• `Biller` and `BillerService`: Full catalog attributes and bounds.
• `FeeConfiguration` and `FeeTier`: Supporting fixed, percentage, and tiered pricing structures.
• `SettlementFile` and `ReconciliationDiscrepancy`: Representing nightly reconciliation files and line-by-line variance auditing.
• `Notification` and `AuditLog`: Supporting multi-channel alerting and immutable security logging.

2. **Fiduciary Balance Invariant & Relationships**
– Model Account-to-Wallet as strict 1-to-1 (`Account "1" --> "1" Wallet`).
– Wallet tracks multiple LedgerEntries and reserves multiple Holds.
– Payment locks funds via 0..1 Hold.
– All monetary quantities must use exact `Decimal` types.

3. **Explicit Realization of the 5 Required Design Patterns**
– Clearly model each of the 5 design patterns required by Section 3.4 of the brief:
• **Adapter & Factory Pattern:** `BillerAdapter` interface (`inquire`, `pay`, `checkStatus`), `BillerFactory`, and concrete implementations (`ElectroCoAdapter`, `AquaCoAdapter`, `TopUpNetAdapter`).
• **Strategy Pattern:** `FeeStrategy` interface and concrete implementations (`FixedFeeStrategy`, `PercentageFeeStrategy`, `TieredFeeStrategy`).
• **State Pattern:** `PaymentState` interface managing valid lifecycle state transitions.
• **Chain of Responsibility Pattern:** `FraudCheckHandler` abstract class with handler chain (`DailyLimitHandler`, `VelocityHandler`, `BlockedAccountHandler`).
• **Observer & Command Pattern:** `PaymentObserver` / `NotificationService` and `RetryPaymentCommand` decoupling external side-effects.

**Output and quality requirements**
• Generate valid Mermaid `classDiagram` code.
• Include visibility indicators (`+` public, `-` private), parameter types, and return types.
• Organize relationships cleanly into entity associations, pattern implementations, and inheritance.

---

### DES-P03 – Refund Sequence Diagram (Failure Handling & Zero Phantom Credits)
Act as a Lead Fintech Payments Orchestration Engineer. Design a complete, step-by-step sequence diagram in Mermaid illustrating the execution and automatic refund of a failed bill payment.

Use Section 2.2, Section 2.5, Section 2.7 (Hard Case 3), and Section 3.3 (Correctness) of the student brief as the primary source of truth.

**Required diagram contents**

1. **Scenario & Protocol Specifications**
– The scenario represents a customer attempting to pay an AquaCo water bill where AquaCo rejects the transaction with a SOAP-style XML fault (`AMOUNT_EXCEEDS_BILL`).
– Model all participating subsystems: Customer, API Gateway, Fraud Engine, Wallet & Ledger Module, Payment Orchestrator, AquaCo Adapter, External AquaCo SOAP Server, and Notification Gateway.

2. **Strict Payment Lifecycle Transitions**
– Enforce the strict finite state machine defined in Section 2.5 with no omitted intermediate steps:
`Initiated` &rarr; `FundsHeld` &rarr; `SentToBiller` &rarr; `Failed` &rarr; `Refunded`.
– Jumping directly from Hold creation to `SentToBiller` without passing through `FundsHeld` is strictly prohibited.

3. **Mathematical Balance Invariant & Zero Phantom Credits**
– Accurately depict how funds are held and released without corrupting the financial ledger:
• At hold creation, funds move from `available_balance` to `held_balance`. No ledger debit has occurred.
• When AquaCo returns the SOAP fault, the payment transitions to `FAILED`.
• To refund, the orchestrator releases the hold (`status = RELEASED`).
• In accordance with the balance formula $\text{available\_balance} = \sum(\text{ledger}) - \sum(\text{active holds})$, releasing the hold immediately restores available balance.
• Do not insert an erroneous CREDIT ledger entry during hold release, as that would generate duplicate phantom money.

4. **External Notifications & Client Response**
– Orchestrator emits `PaymentFailed` event to Notification Gateway.
– Gateway asynchronously delivers localized SMS notification to customer explaining the biller refusal.
– API Gateway returns HTTP 422 Unprocessable Entity with error code and confirmation that funds remain available.

**Output and quality requirements**
• Output valid Mermaid `sequenceDiagram` syntax with `autonumber` enabled.
• Ensure notes and messages are clean of special characters that break Mermaid parsing (no semicolons in text, no unescaped `#` symbols, no HTML angle brackets).

---

### DES-P04 – Bill Payment Sequence Diagram (Balanced Multi-Party Double-Entry Ledger)
Act as a Principal Payment Systems Architect & Ledger Specialist. Create an end-to-end Mermaid sequence diagram modeling a complete, successful utility bill payment with real-time inquiry, server-calculated fees, and balanced double-entry ledger settlement.

Follow Egyptian fintech rules, Section 2.2, Section 2.6, and Section 2.7 of the student brief as the absolute source of truth.

**Required diagram contents**

1. **Stage A: Real-Time Bill Inquiry & Server Fee Calculation**
– Customer initiates debt inquiry with ElectroCo meter number.
– ElectroCo Adapter queries external REST/JSON API and returns debt amount (350.00 EGP).
– Core `Fees & Commissions Module` dynamically computes the service fee on the server using the configured fee strategy (Fixed fee = 2.50 EGP). The client is never trusted to calculate fees.
– Customer receives inquiry summary displaying: Bill = 350.00 EGP, Fee = 2.50 EGP, Total Due = 352.50 EGP.

2. **Stage B: Payment Execution & Hard Case 4 Branching**
– Customer submits payment confirmation with unique `IdempotencyKey`.
– Engine executes Idempotency check: if key exists in cache, return cached receipt immediately without duplicate deduction.
– If key is new, transition payment to `INITIATED`.
– Engine evaluates Fraud, Limit & Velocity Chain.
– **Hard Case 4 Handling:** Model an explicit `alt` branch where limit or velocity checks fail (e.g., velocity > 5 req/60s). Engine transitions payment to `REJECTED`, returns HTTP 422, and terminates with 0 funds held.
– If validation passes: Wallet reserves 352.50 EGP in `HOLDS` table, decreasing available balance. Payment transitions to `FUNDS_HELD`.

3. **Biller Dispatch & Confirmation**
– Payment transitions to `SENT_TO_BILLER`.
– Adapter invokes ElectroCo `POST /api/v1/bills/pay`.
– ElectroCo confirms payment with HTTP 200, status `PAID`, and external transaction ID `ELEC-5544`.

4. **Balanced Multi-Party Double-Entry Ledger (FR-5 & FR-17)**
– Inside an atomic database transaction, transition payment to `COMPLETED` and capture the hold.
– Model balanced double-entry ledger entries using an `alt / else` block:
• **Direct Customer Payment (No Agent):**
  - Customer Wallet: `DEBIT 352.50 EGP`
  - Biller Settlement Payable Account: `CREDIT 350.00 EGP`
  - PayLink Fee Income Account: `CREDIT 2.50 EGP`
  - Total Debits (352.50) == Total Credits (350.00 + 2.50).
• **Agent-Assisted Payment (FR-17):**
  - Customer Wallet: `DEBIT 352.50 EGP`
  - Biller Settlement Payable Account: `CREDIT 350.00 EGP`
  - PayLink Fee Income Account: `CREDIT 1.50 EGP`
  - Agent Wallet Commission: `CREDIT 1.00 EGP` (40% of 2.50 EGP fee)
  - Total Debits (352.50) == Total Credits (350.00 + 1.50 + 1.00).

5. **Asynchronous Alerts & Customer Receipt**
– PaymentCompleted event emitted to Notification Gateway for async SMS/push dispatch.
– API Gateway returns HTTP 200 with final receipt and external biller reference.

**Output and quality requirements**
• Pure Mermaid `sequenceDiagram` syntax with `autonumber`.
• Visual grouping using `rect rgb(...)` blocks distinguishing Stage A from Stage B.
• Clean, unescaped text adhering strictly to Mermaid statement grammar.

---

### DES-P05 – Database ERD (14 Relational Tables covering all Hard Cases)
Act as a Senior Database Administrator & Fintech Data Architect. Design a normalized, relational Entity-Relationship Diagram in Mermaid for PayLink's PostgreSQL database.

The schema must cover all mandatory functional modules, satisfy 3NF principles where appropriate, and provide concrete tables supporting all 8 Hard Cases defined in Section 2.7 of the student brief.

**Required diagram contents**

1. **Table Coverage (Minimum 10 tables required; target 14 relational tables)**
– `ACCOUNTS`: id (PK), national_id, phone_number, email (all three nullable for SYSTEM accounts, UNIQUE for customers/agents), role, verification_level, status, `blocked_until` (timestamp for velocity block expiration), daily_spent_amount, daily_limit_reset_at, timestamps.
– `WALLETS`: id (PK), account_id (FK, UK), currency, available_balance, held_balance, timestamps.
– `LEDGER_ENTRIES`: id (PK), wallet_id (FK), payment_id (FK, nullable), transaction_reference (UK), direction (DEBIT/CREDIT), amount, balance_after, description, created_at.
– `HOLDS`: id (PK), wallet_id (FK), payment_id (FK, UK), amount, status (HELD/CAPTURED/RELEASED), expires_at, timestamps.
– `BILLERS` and `BILLER_SERVICES`: Provider catalog, protocols, service boundaries, and required field definitions.
– `FEE_CONFIGURATIONS` and `FEE_TIERS`: Configurable fee rules supporting fixed, percentage, and tiered rates with promo windows.
– `PAYMENTS` and `PAYMENT_STATUS_HISTORY`: Central payment records with idempotency_key (UK), external biller_transaction_id, fee_amount, agent_commission, and immutable audit history of all state transitions.
– `BILLER_CALLBACKS`: Unique `callback_reference` (UK) storing asynchronous webhook payloads for Hard Case 6 deduplication.
– `SETTLEMENT_FILES` and `RECONCILIATION_DISCREPANCIES`: Ingesting daily biller settlement files and logging matched, missing, or mismatched records for Hard Case 7 reconciliation.
– `NOTIFICATIONS`: Dispatch records with retry counts, channel, template codes, and delivery statuses (including UNDELIVERED per FR-23).
– `SYSTEM_CONFIGURATIONS`: Key-value configuration store for dynamic runtime threshold and limit management (FR-24).
– `AUDIT_LOGS`: Append-only compliance trail recording actor, action, affected entity, before/after JSON states, and IP address (FR-25).

2. **Precise Cardinality & Nullability Constraints**
– `ACCOUNTS ||--|| WALLETS`: Strict 1:1 ownership.
– `ACCOUNTS |o--o{ PAYMENTS : agent_processes`: Optional agent involvement (0 or 1 agent per payment).
– `PAYMENTS |o--o{ LEDGER_ENTRIES : generates`: Nullable payment_id for non-payment ledger writes (top-ups, manual adjustments).
– `PAYMENTS |o--o{ RECONCILIATION_DISCREPANCIES : referenced_in`: Nullable payment_id for external discrepancies absent from PayLink database.
– `BILLERS ||--o{ SETTLEMENT_FILES`: Matching class diagram naming conventions.

**Output and quality requirements**
• Generate valid Mermaid `erDiagram` code.
• Include PK and FK tags alongside field type annotations.
• Accurately quote string constraints and explanatory comments.

---

### DES-P06 – Payment State Machine & Section 2.5 Lifecycle
Act as a Senior Payment Systems Reliability Architect. Create a formal finite state machine diagram in Mermaid using `stateDiagram-v2` specifying the complete lifecycle of a PayLink bill payment.

Use Section 2.5 (Payment life cycle), Section 2.6 (Business rules), and Hard Cases 1 & 2 of the student brief as the absolute source of truth.

**Required diagram contents**

1. **Finite States Representation**
– Accurately model all mandatory lifecycle states:
• `Initiated` (Payment request received and validated)
• `FundsHeld` (Amount successfully reserved in customer wallet hold)
• `Rejected` (Initial fraud/limit failure or insufficient balance; terminal)
• `SentToBiller` (Payload dispatched downstream to external biller adapter)
• `Completed` (Biller confirms success; hold converted to permanent charge; terminal)
• `Failed` (Biller refuses transaction or timeout resolved as unpaid)
• `Unknown` (Biller request times out after 10 seconds; funds strictly held)
• `Refunded` (Held funds restored to available balance; terminal)
– Explicitly mark `Rejected`, `Completed`, and `Refunded` as final states terminating at `[*]`.

2. **Valid Transition Invariants (Section 2.5)**
– Enforce the strict transition matrix defined in Section 2.5 with no unauthorized transitions:
• `Initiated` &rarr; `FundsHeld` (Fraud checks pass and wallet has enough funds)
• `Initiated` &rarr; `Rejected` (Fraud check fails or funds are insufficient)
• `FundsHeld` &rarr; `SentToBiller` (Request sent to biller adapter)
• `SentToBiller` &rarr; `Completed` (Biller confirms PAID)
• `SentToBiller` &rarr; `Failed` (Biller refuses with error code)
• `SentToBiller` &rarr; `Unknown` (No response within 10-second timeout per Hard Case 2)
• `Unknown` &rarr; `Completed` (Biller later confirms via callback, retry query, or settlement file)
• `Unknown` &rarr; `Failed` (Biller later refuses or nightly reconciliation confirms no payment)
• `Failed` &rarr; `Refunded` (Hold released back to customer wallet)

3. **Strict Unknown State Handling & No Auto-Refund Rule**
– Accurately highlight the core fintech invariant: A payment in `Unknown` is NEVER refunded automatically.
– Funds must strictly remain in `held_balance` until conclusive confirmation is received from the biller or nightly settlement file.

4. **Annotations & Notes**
– Include descriptive notes documenting:
• Note on `Unknown`: "A payment in UNKNOWN is NEVER refunded automatically! Money stays held until conclusive verification (FR-13)."
• Note on `Completed`: "Hold is captured into permanent debit. Agent commission is credited if applicable (FR-17)."

**Output and quality requirements**
• Generate valid Mermaid code using `stateDiagram-v2`.
• Clean transition descriptions and readable layout.
• Ensure full consistency with all other 5 Phase 1 design models.
---

### DEV-P01 – Phase 1 DevOps Planning

Act as an experienced DevOps Engineer and Software Engineering Project Advisor. Carefully analyze the PayLink Year Work Project assignment brief and identify the exact responsibilities and deliverables required for Phase 1.

**Context:**

The project uses Python and FastAPI. The team has already created a private GitHub repository and divided responsibilities between Requirements, Design, and DevOps.

**Required tasks:**

1. Identify all DevOps-related Phase 1 requirements from the assignment brief.
2. Separate mandatory Phase 1 tasks from Phase 2 implementation tasks.
3. Identify the required Docker, Docker Compose, GitHub Actions, and repository configuration.
4. Define the minimum application and testing skeleton required for Phase 1.
5. Provide a practical implementation sequence.
6. Explain how to verify each deliverable before submission.

**Output requirements:**

- Follow the assignment brief as the primary source of truth.
- Do not introduce unnecessary Phase 2 implementation.
- Provide actionable steps and commands.
- Clearly distinguish completed, pending, and unverified requirements.

---

### DEV-P02 – FastAPI Foundation and Automated Testing

Act as a Senior Python Backend Engineer. Help me create the minimum working application foundation for the PayLink project using Python and FastAPI.

**Required implementation:**

1. Create a FastAPI application inside `app/main.py`.
2. Configure the application title, description, and version.
3. Implement a health-check endpoint using `GET /health`.
4. Return a JSON response indicating that the application is healthy.
5. Create an automated test using Pytest and FastAPI TestClient.
6. Store the test inside `Test/test_main.py`.
7. Prepare a `requirements.txt` containing the necessary dependencies.

**Constraints:**

- Keep the application minimal because this is Phase 1.
- Do not implement wallet, payments, biller integrations, or business logic.
- Ensure that the application can run locally and inside Docker.
- Ensure the test verifies both the HTTP status code and response body.

**Expected result:**

A working FastAPI skeleton with at least one passing automated test.

---

### DEV-P03 – Docker and Microsoft SQL Server Setup

Act as a Senior DevOps Engineer. Design a Docker-based development environment for the PayLink backend using Python, FastAPI, and Microsoft SQL Server 2025 Developer Edition.

**Required components:**

1. A Dockerfile for the FastAPI application.
2. A Docker Compose configuration containing:
   - FastAPI application service.
   - Microsoft SQL Server 2025 Developer service.
3. A persistent Docker volume for SQL Server data.
4. A SQL Server health check.
5. Application startup dependency on database health.
6. Environment-variable configuration for database credentials.
7. A `.env.example` file without real credentials.

**Security requirements:**

- The FastAPI container must run using a non-root user.
- Do not hardcode database passwords in Dockerfile or Compose.
- Do not expose secrets through Git commits.
- Optimize Dockerfile layers and dependency installation.

**Verification requirements:**

- Docker Compose configuration must validate successfully.
- Both containers must start successfully.
- SQL Server must reach a healthy state.
- FastAPI must respond successfully to its health-check endpoint.

Do not claim that the application has an active database connection unless that connection is actually implemented and tested.

---

### DEV-P04 – Dockerfile Security and Vulnerability Analysis

Act as a Container Security Engineer. Review my Dockerfile and Docker vulnerability scan results.

**Context:**

The application uses Python 3.14 with a Debian Slim base image. SonarLint reported a root-user security warning and Dockerfile optimization issues. Docker Scout also reported high-severity vulnerabilities in the base image.

**Required tasks:**

1. Identify the security implications of running the application as root.
2. Modify the Dockerfile to create and use a dedicated non-root application user.
3. Improve Dockerfile layer organization by combining consecutive RUN instructions where appropriate.
4. Recommend safe base-image updates.
5. Explain the difference between operating-system vulnerabilities and Python package vulnerabilities.
6. Analyze Docker Scout findings and identify which vulnerabilities have available fixed versions.
7. Distinguish between vulnerabilities that can be fixed and vulnerabilities without an available fix.

**Important constraints:**

- Do not suppress security warnings.
- Do not claim that vulnerabilities are resolved without a new scan.
- Do not blindly upgrade dependencies without considering compatibility.
- Verify the final built application image rather than relying only on the base-image scan.

**Expected result:**

A more secure Dockerfile, documented vulnerability findings, and a clear verification process.

---

### DEV-P05 – GitHub Actions CI Pipeline

Act as a Senior DevOps Engineer. Create a GitHub Actions Continuous Integration workflow for the PayLink backend project.

**Project configuration:**

- Backend: Python 3.14.
- Framework: FastAPI.
- Testing: Pytest.
- Linting: Ruff.
- Containerization: Docker.

**Required workflow:**

1. Trigger the workflow on pushes to repository branches.
2. Trigger the workflow on Pull Requests targeting `main`.
3. Support manual execution.
4. Checkout the repository.
5. Set up the required Python version.
6. Install dependencies from `requirements.txt`.
7. Run Ruff checks against the application and tests.
8. Execute automated tests using Pytest.
9. Build the Docker image.

**Security requirements:**

- Use official, maintained GitHub Actions.
- Apply the minimum required workflow permissions.
- Do not expose environment secrets in logs.
- Keep the workflow readable and maintainable.

**Expected result:**

A CI pipeline that automatically checks code quality, executes tests, and verifies that the Docker image can be built before changes are merged into the main branch.

---

### PROD-P01 – Core 16-Table ERD Models, Alembic Migration, and Accounts/Wallet Module (TDD)
**Role:** Senior Fintech Backend Engineer (Python / FastAPI / SQLAlchemy).

**Context:**
We are implementing Phase 2 of PayLink inside `PayLink-Backend-System`, strictly following our Phase 1 database ERD (`Docs/design/database-erd.mmd`) and requirements (`Docs/Requirements.md`).

**Constraints:**
1. Follow Test-Driven Development (TDD): write failing pytest tests first, then implementation, then refactoring.
2. Implement all 16 relational tables from our ERD with Alembic migrations stored in `alembic/`.
3. Never use `float` for money; use `Decimal` / `Numeric(12, 2)` everywhere.
4. Implement dual-balance wallets (`available_balance` and `held_balance`), double-entry immutable `ledger_entries`, row-level locking (`with_for_update()` on non-SQLite), and `audit_logs` on every money movement and KYC change.
5. Preserve `GET /health` returning `{"status": "healthy"}` so existing Phase 1 tests pass.

**Output Format:**
Python modules + pytest test suite (`Test/test_accounts_wallet.py`) passing `ruff check` and `pytest --cov=app`.

---

### PROD-P02 – 20+ REST Endpoints, Fees Strategy, Fraud Velocity Rule, and Concurrency Locking (TDD)
**Role:** Principal Distributed Systems & Payments Architect.

**Context:**
Continuing PayLink Phase 2 (`feature/users-kyc-endpoints`), we need to expand the Modular Monolith to at least 20 OpenAPI-documented REST endpoints covering Biller Catalog, Admin runtime configuration and daily reports, Support operations (search history, block/unblock, manual refund approval, audit logs), Fees Strategy, Fraud Chain of Responsibility, Payment State Machine, and CSV Reconciliation.

**Constraints:**
1. Follow TDD (Red -> Green -> Refactor commits) for Biller/Admin/Support and Payments/Fraud/Fees.
2. Apply Design Patterns: Strategy (Fixed, Percentage, Tiered, Promotional fees + 40% agent commission), Chain of Responsibility (AccountBlocked -> SingleLimit 5-10k -> DailyLimit 5k/30k -> Velocity >5 payments in 60s blocks account for 10 mins), and State Machine (Section 2.5 transitions only).
3. Handle Hard Case #1 (Idempotency-Key returns original payment without double charge), Hard Case #4 (concurrent payments on the same wallet never produce negative balance), and Hard Case #7 (nightly CSV reconciliation flags status mismatches).
4. All code must pass `ruff check` and achieve >= 70% coverage.

**Output Format:**
Modular FastAPI routers, services, schemas, and pytest tests in `Test/test_admin_support.py`, `Test/test_payments_fraud_fees.py`, and `Test/test_reconciliation_and_openapi.py`.


## DEV-P06 – GitHub Actions CI Workflow

**Author:** Marina Emad  
**Date:** 12/12/2026  
**Stage:** Phase 2 – Quality & DevOps  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior DevOps Engineer working on the PayLink backend project.

Inspect the existing repository structure, Python dependencies, application modules, tests, and Docker configuration.

Create or update `.github/workflows/ci.yml` to implement a reliable CI pipeline for the project.

The workflow should:

1. Run automatically on pushes and pull requests.
2. Set up the appropriate Python environment.
3. Install the project's dependencies.
4. Run Ruff for linting.
5. Run the automated test suite using pytest.
6. Measure test coverage and enforce the project's required coverage threshold.
7. Build the Docker image to verify that the Docker configuration is valid.

Important requirements:
- Focus coverage measurement on the modules containing the core business logic rather than measuring the entire application.
- Avoid allowing unrelated application modules to dilute domain logic coverage.
- Follow the repository's actual structure and existing configuration.
- Do not overwrite unrelated changes or modify application logic unnecessarily.
- Keep the workflow readable and maintainable.
- Validate the workflow configuration and report any issues found.

**Result / Fixes:**

The initial CI configuration measured coverage across the entire application, which reduced the focus on core business-logic coverage.

This was fixed by changing the coverage target to include only the modules containing the core business logic.

Ruff and the full test suite passed after the changes.


---

## DEV-P07 – Backend Dockerfile

**Author:** Marina Emad  
**Date:** 12/12/2026  
**Stage:** Phase 2 – Quality & DevOps  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior DevOps Engineer.

Inspect the existing PayLink backend repository and generate or improve the Dockerfile required to containerize the backend application.

Before making changes:
- Inspect the project structure.
- Identify the Python version and dependencies.
- Identify the actual application entry point.
- Check the existing configuration and environment variables.
- Reuse the project's existing requirements and conventions.

The Dockerfile should:

1. Use an appropriate Python base image.
2. Install the required dependencies correctly.
3. Use an efficient layer structure to avoid unnecessary rebuilds.
4. Avoid copying unnecessary files into the image.
5. Avoid hardcoding credentials or sensitive environment variables.
6. Follow container security best practices, including non-root execution where compatible with the application.
7. Start the application using the correct command for the existing project.

Do not invent file paths, dependencies, or application commands. Base all decisions on the actual repository.

After implementation, explain the Dockerfile and validate that the image can be built successfully.

**Result / Fixes:**

The Dockerfile was reviewed and refined against the actual PayLink repository structure and its containerization requirements.


---

## DEV-P08 – Docker Compose Configuration

**Author:** Marina Emad  
**Date:** 12/12/2026  
**Stage:** Phase 2 – Quality & DevOps  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior DevOps Engineer working on the PayLink backend system.

Inspect the existing Dockerfiles, application configuration, environment variables, and service structure.

Generate or improve the `docker-compose.yml` file to run the PayLink system locally.

The configuration should account for the services required by the existing project, including:

- Backend API
- Database
- Message broker
- Background worker
- Mock biller services
- TopUpNet callback receiver, where applicable

Requirements:

1. Configure service dependencies correctly.
2. Set up networking so services can communicate.
3. Use environment variables for configuration.
4. Add persistent storage where required.
5. Configure suitable health checks for services that expose health endpoints.
6. Avoid hardcoding secrets.
7. Ensure the configuration follows the existing Dockerfiles and project structure.
8. Make the setup easy to start and maintain.

Inspect the callback receiver specifically:
- Ensure it exposes a health endpoint.
- Configure its Docker Compose health check to call the correct endpoint.
- Do not assume a service is healthy just because its container is running.

Validate the Compose configuration and, where possible, rebuild and start the services to verify their health.

Do not invent service names, ports, environment variables, or commands. Use the existing repository as the source of truth.

**Result / Fixes:**

The callback receiver initially did not expose a dedicated health endpoint.

This was fixed by:
- Adding `GET /health` to the callback receiver.
- Updating its Docker Compose health check to target that endpoint.
- Rebuilding the callback receiver.
- Confirming that the endpoint returns HTTP 200.
- Confirming that Docker Compose reports the callback receiver as healthy.

Additionally, the remaining `datetime.utcnow()` calls were replaced with UTC-aware clock reads while keeping timestamps naive for compatibility with the existing database.

Ruff, the full test suite, and `git diff --check` passed.

---

## MOCK-P01 – AquaCo Mock Biller Service

**Author:** Mohamed Salah  
**Stage:** Phase 1 – Mock Biller Development  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Backend Engineer specializing in API development and external financial service integrations.

Help me implement a standalone mock external biller service named AquaCo for the PayLink project.

AquaCo represents a water utility provider and must simulate a SOAP/XML-based external biller integration.

**Required implementation:**

1. Create a standalone FastAPI mock service inside `mocks/aquaco/`.
2. Implement a bill inquiry endpoint that accepts the required customer or bill reference information.
3. Implement a bill payment endpoint that simulates payment submission to the external provider.
4. Use SOAP/XML-style request and response structures to simulate the provider's communication protocol.
5. Support successful and rejected payment scenarios.
6. Return realistic bill information, provider response codes, and transaction references.
7. Implement a health-check endpoint.
8. Create a dedicated `requirements.txt`.
9. Create a Dockerfile for the service.

**Important constraints:**

- Keep the mock service independent of the main PayLink application.
- Follow the existing project structure and naming conventions.
- Simulate realistic external provider behavior.
- Do not implement actual financial transactions.
- Keep the service suitable for independent execution and Docker Compose integration.
- Do not introduce unnecessary dependencies or unrelated functionality.

**Expected result:**

A standalone AquaCo mock service that simulates a SOAP/XML water bill provider and can be used to test PayLink's external biller integration.

---

## MOCK-P02 – ElectroCo Mock Biller Service

**Author:** Mohamed Salah  
**Stage:** Phase 1 – Mock Biller Development  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Backend Engineer specializing in REST API development and payment integrations.

Help me implement a standalone mock external biller service named ElectroCo for the PayLink project.

ElectroCo represents an electricity utility provider and must simulate a REST/JSON-based external biller integration.

**Required implementation:**

1. Create a standalone FastAPI mock service inside `mocks/electroco/`.
2. Implement a bill inquiry endpoint.
3. Implement a bill payment endpoint.
4. Use JSON request and response formats.
5. Support successful and rejected payment scenarios.
6. Return realistic bill information, payment statuses, error codes, and provider transaction references.
7. Implement a health-check endpoint.
8. Create a dedicated `requirements.txt`.
9. Create a Dockerfile for the service.

**Important constraints:**

- Keep the mock service independent of the main PayLink application.
- Follow the existing project structure and naming conventions.
- Simulate realistic electricity bill payment behavior.
- Do not implement actual financial transactions.
- Ensure that the service can run independently and inside Docker.
- Keep the API endpoints and response formats consistent with the integration requirements.

**Expected result:**

A standalone ElectroCo mock service that simulates a REST/JSON electricity bill provider for integration and testing purposes.

---

## MOCK-P03 – TopUpNet Mock Biller Service and Callback Receiver

**Author:** Mohamed Salah  
**Stage:** Phase 1 – Mock Biller Development  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Backend Engineer specializing in asynchronous payment integrations and webhook-based systems.

Help me implement a standalone mock external biller service named TopUpNet for the PayLink project.

TopUpNet represents a telecommunications and mobile top-up provider. Its integration must simulate asynchronous payment processing and callback notifications.

**Required implementation:**

1. Create a standalone FastAPI mock service inside `mocks/topupnet/`.
2. Implement a top-up request endpoint.
3. Simulate asynchronous payment processing.
4. Support different payment outcomes, including accepted, rejected, and pending statuses.
5. Generate unique provider transaction references.
6. Implement callback notification functionality.
7. Create a separate callback receiver using `callback_receiver.py`.
8. Implement health-check endpoints for the mock provider and callback receiver.
9. Create the required `requirements.txt` and Dockerfiles.

**Important constraints:**

- Keep the mock provider independent of the main PayLink application.
- Simulate realistic asynchronous provider behavior.
- Do not assume that accepting a request means that the payment is completed.
- Preserve the distinction between payment acceptance and final payment confirmation.
- Ensure that callback notifications contain the required transaction reference and payment status.
- Keep the callback receiver independently runnable.

**Expected result:**

A standalone TopUpNet mock service and callback receiver capable of simulating asynchronous top-up processing and webhook notifications.

---

## ADR-P01 – Biller Integration Architecture

**Author:** Mohamed Salah  
**Stage:** Phase 1 – Architecture Decision Records  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Software Architect specializing in modular backend systems and external service integrations.

Help me write an Architecture Decision Record (ADR-001) for the PayLink project documenting the Biller Integration Architecture.

**Context:**

PayLink integrates with multiple external biller providers that use different communication protocols:

- ElectroCo uses REST/JSON.
- AquaCo uses SOAP/XML.
- TopUpNet uses asynchronous REST communication and callback notifications.

The system needs a consistent internal integration approach without coupling the core payment processing logic to individual provider implementations.

**Required ADR sections:**

1. Title and status.
2. Context and problem statement.
3. Architectural decision.
4. Considered alternatives.
5. Reasons for selecting the chosen approach.
6. Positive consequences.
7. Negative consequences and trade-offs.

**Requirements:**

- Explain the challenges of integrating providers that use different protocols and response formats.
- Consider an adapter-based architecture for isolating provider-specific implementation details.
- Explain how a common internal interface can standardize communication with external billers.
- Address how the architecture supports adding new billers without modifying the core payment processing logic.
- Discuss the separation between internal payment processing and external provider communication.
- Keep the decision consistent with the PayLink requirements and system design.

**Expected result:**

A clear and technically justified ADR documenting the selected Biller Integration Architecture, the considered alternatives, and the consequences of the decision.

---

## ADR-P02 – Event-Driven Architecture

**Author:** Mohamed Salah  
**Stage:** Phase 1 – Architecture Decision Records  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Software Architect specializing in distributed systems and event-driven architectures.

Help me write ADR-002 for the PayLink project, documenting the architectural decision regarding Event-Driven Architecture.

**Context:**

PayLink handles payment operations that may involve asynchronous processing, external biller callbacks, notifications, retries, and background operations.

Some operations cannot be treated as immediate synchronous requests because external providers may process transactions asynchronously or return delayed results.

**Required ADR sections:**

1. Title and status.
2. Context and problem statement.
3. Architectural decision.
4. Considered alternatives.
5. Reasons for selecting the chosen approach.
6. Positive consequences.
7. Negative consequences and trade-offs.

**Requirements:**

- Explain the need to decouple payment processing from asynchronous operations.
- Consider payment-related events, external callbacks, and notification delivery.
- Explain how event-driven communication can reduce dependencies between system modules.
- Discuss how background processing can support retries and other asynchronous operations.
- Address possible challenges involving duplicate events, event failures, and processing reliability.
- Explain the implications of adopting this architecture in the PayLink system.
- Keep the decision consistent with the project requirements and payment lifecycle.

**Expected result:**

A technically justified ADR documenting the Event-Driven Architecture decision, its alternatives, and its implications for PayLink.

---

## ADR-P03 – Payment Reconciliation and Reliability

**Author:** Mohamed Salah  
**Stage:** Phase 1 – Architecture Decision Records  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Fintech Software Architect specializing in payment reliability, transaction reconciliation, and financial correctness.

Help me write ADR-003 for the PayLink project, documenting the architectural decision for Payment Reconciliation and Reliability.

**Context:**

PayLink communicates with external biller providers. External payment responses may be delayed, lost, duplicated, or inconsistent with internal payment records.

The system must maintain financial correctness and avoid duplicate payment processing, incorrect refunds, and inconsistencies between internal and external transaction statuses.

**Required ADR sections:**

1. Title and status.
2. Context and problem statement.
3. Architectural decision.
4. Considered alternatives.
5. Reasons for selecting the chosen approach.
6. Positive consequences.
7. Negative consequences and trade-offs.

**Requirements:**

- Explain the importance of reconciling internal payment records against external settlement information.
- Consider delayed responses and payments with unknown outcomes.
- Explain how reconciliation can identify missing, duplicated, or mismatched transactions.
- Address idempotency and duplicate payment processing.
- Explain how the system should preserve customer funds safely until payment outcomes are confirmed.
- Consider the role of settlement files and reconciliation processes.
- Discuss the reliability and operational trade-offs of the selected approach.
- Keep the decision consistent with the PayLink payment lifecycle and financial correctness requirements.

**Expected result:**

A clear ADR documenting the selected payment reconciliation and reliability approach and explaining how it protects the consistency of financial transactions.

---

## BILLER-P01 – Phase 2 Biller Adapters Implementation

**Author:** Mohamed Salah  
**Date:** 13/12/2026  
**Stage:** Phase 2 – Backend Development / Biller Integration  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior Python Backend Engineer specializing in Fintech Payment Integrations.

We are continuing Phase 2 implementation of the PayLink Backend System. The project already contains the core backend modules, mock biller services, and biller integration interfaces.

Help me implement and integrate the provider-specific biller adapters into the existing application.

**Required implementation:**

1. Inspect the existing repository structure and identify the biller integration module.
2. Review the existing `BillerAdapter` interface and related data structures.
3. Implement the ElectroCo adapter using its REST/JSON API.
4. Implement the AquaCo adapter using its SOAP/XML API.
5. Implement the TopUpNet adapter using its asynchronous API and callback-based payment flow.
6. Implement the required adapter operations according to the existing interface:
   - `inquire_bill`
   - `submit_payment`
   - `get_payment_status`
7. Map provider-specific responses to the standard internal biller payment result and status structures.
8. Handle HTTP errors, timeouts, unsuccessful responses, and invalid provider responses.
9. Use the existing project configuration and environment variables.
10. Integrate the adapters with the existing biller integration module without changing unrelated application logic.

**Important constraints:**

- Inspect the actual repository files before suggesting modifications.
- Use the existing mock biller implementations as the source of truth for endpoint paths, request formats, and response structures.
- Do not invent API endpoints, payload fields, or response formats.
- Preserve the existing shared adapter interface.
- Keep provider-specific communication logic inside the corresponding adapter.
- Avoid duplicating shared functionality.
- Do not modify unrelated modules or existing business rules.
- Preserve the existing architecture and naming conventions.

**Implementation approach:**

Work incrementally and one file at a time.

For every modification:

1. Specify the exact file path.
2. Identify the existing code that needs to be changed.
3. Tell me exactly what to remove.
4. Provide the exact replacement code.
5. Explain where new code should be inserted.
6. Wait for me to verify the result before proceeding to the next modification.

**Expected result:**

Three provider-specific adapters integrated with the existing PayLink biller integration architecture, following the shared interface and the actual mock provider APIs.

---

## BILLER-P02 – TopUpNet Docker Compose and Callback Integration

**Author:** Mohamed Salah  
**Date:** 13/12/2026  
**Stage:** Phase 2 – DevOps / Biller Integration  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior DevOps Engineer and Backend Integration Engineer.

Help me integrate the TopUpNet mock provider and its callback functionality into the existing PayLink Docker environment.

The project already contains Docker services and configuration for the backend, database, and other mock billers. The goal is to integrate TopUpNet without breaking the existing environment.

**Required tasks:**

1. Inspect the existing `docker-compose.yml`.
2. Inspect the TopUpNet mock service implementation.
3. Inspect the callback receiver implementation.
4. Identify the actual ports, service names, environment variables, and communication requirements.
5. Configure the TopUpNet service in Docker Compose.
6. Configure the callback receiver and its required networking.
7. Ensure that the backend API can communicate with the TopUpNet provider using the correct internal service address.
8. Configure the callback destination and required environment variables.
9. Add or preserve suitable health checks for the relevant services.
10. Preserve the existing SQL Server, backend API, and other mock biller services.

**Important constraints:**

- Use the actual repository files as the source of truth.
- Do not invent service names, ports, or environment variables.
- Do not replace the entire Compose file unnecessarily.
- Do not modify unrelated Docker services.
- Avoid destructive Docker commands.
- Do not assume a running container is healthy without checking its actual health status.
- Preserve the existing project network and volume configuration.

**Verification requirements:**

1. Validate the Docker Compose configuration.
2. Start the required containers.
3. Check container status and port mappings.
4. Verify the relevant health endpoints.
5. Verify communication between the backend and TopUpNet.
6. Verify that the callback receiver is reachable and can handle callback requests.
7. Run the relevant integration tests.

**Expected result:**

A working TopUpNet mock provider and callback integration within the existing PayLink Docker environment, without breaking the other services.

---

## BILLER-P03 – Phase 2 CI Compatibility and Quality Validation

**Author:** Mohamed Salah  
**Date:** 13/12/2026  
**Stage:** Phase 2 – Quality Assurance / DevOps  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Act as a Senior DevOps Engineer responsible for validating the Phase 2 implementation of the PayLink Backend System.

Inspect the existing GitHub Actions CI workflow and the project configuration. Help me verify that the implementation passes the same quality checks and Docker build requirements used by the existing CI pipeline.

**Important instruction:**

Do not modify the existing CI workflow simply to make the checks pass. The implementation must be compatible with the existing pipeline.

**Required validation:**

1. Inspect the existing CI workflow and identify its exact commands.
2. Verify the Python interpreter and dependency versions used by the project.
3. Install the dependencies according to the existing `requirements.txt`.
4. Run Ruff using the exact command specified in CI.
5. Run the complete Pytest suite.
6. Execute the exact CI coverage command.
7. Verify that the required coverage threshold is reached.
8. Validate Docker Compose configuration using the required environment variables.
9. Build the backend API Docker image.
10. Build the ElectroCo mock Docker image.
11. Build the AquaCo mock Docker image.
12. Build the TopUpNet mock Docker image.
13. Build the TopUpNet callback receiver Docker image.
14. Build the database initialization Docker image.

**Important constraints:**

- Follow the existing `requirements.txt`.
- Respect the project's Python and dependency versions.
- Investigate dependency conflicts before changing application code.
- Do not lower the coverage threshold.
- Do not skip failing tests.
- Do not change CI commands to hide implementation problems.
- Use the correct project virtual environment when running local commands.
- Provide exact Windows PowerShell commands where applicable.
- Execute the checks step by step and evaluate their actual output.
- Distinguish between checks that passed locally and checks verified by GitHub Actions.

**Expected result:**

A complete local validation of the existing CI quality-check pipeline, confirming that linting, automated tests, coverage, Docker Compose configuration, and all required Docker image builds succeed.

---

## BILLER-P04 – Phase 2 Biller Integration Review

**Author:** Mohamed Salah  
**Date:** 13/12/2026  
**Stage:** Phase 2 – Biller Integration Review  
**Tool:** Claude – Claude Sonnet 5.5

**Prompt:**

*(Translated from Arabic and organised in the log format.)*

We are building the PayLink project. I am Salah, and the attached material shows my part in Phase 2.

Attached:

- The team Phase 2 plan.
- The student brief.
- A screenshot of a review of PR #15.

Read the project repository now.

**Result / Fixes:**

The review found that `PaymentOrchestrator` still confirmed every payment without calling a biller, and that the adapter factory, the TopUpNet callback endpoint, and the adapter tests were missing.

The findings were accepted and used to define the work in BILLER-P05.

---

## BILLER-P05 – Adapter Wiring, TopUpNet Callback and Hard Case Tests

**Author:** Mohamed Salah  
**Date:** 13/12/2026  
**Stage:** Phase 2 – Biller Integration  
**Tool:** Claude – Claude Sonnet 5.5

**Prompt:**

*(Translated from Arabic and organised in the log format. The required items come from the attached screenshot.)*

Complete the work that is still missing. Do not create a new branch. Add the changes to the existing one in a new commit.

The work should:

1. Add `BillerAdapterFactory` and connect it to `PaymentOrchestrator`, so that payments call the mock billers (`UNKNOWN` on timeout, `FAILED -> REFUNDED` on refusal).
2. Add the TopUpNet callback endpoint and ignore duplicate calls.
3. Write tests for the adapters and for Hard Cases #2, #3, #6 and #8.

Important requirements (sent as a correction):

- Implement only the items listed above.
- Do not include the Phase 3 work.

**Result / Fixes:**

The first attempt went beyond the requested scope by adding RabbitMQ, background workers and notifications. It was stopped, and only the three requested items were kept.

Ruff and the full test suite passed on Python 3.14 (45 tests). The payment flow was also tried against the mock billers using SQLite; it was not tried on SQL Server or Docker.

---

### PROD-P03 – Simple CLI Client for PayLink Demo & Verification
**Author:** Hady  
**Tool:** Google Gemini (Antigravity)

**Role:** Python Backend & CLI Engineer.

**Context:**
Phase 2 requires a simple command-line client or web page to interact with the PayLink backend (`cli.py`) for demoing registration, wallet top-up, biller listing, fee preview, bill payment, and payment status tracking.

**Constraints:**
1. Use `httpx` (already in `requirements.txt`) so no new dependencies are needed.
2. Match the exact existing FastAPI routes in `PayLink-Backend-System` (`/api/v1/accounts/register`, `/api/v1/wallets/{id}/top-up`, `/api/v1/billers`, `/api/v1/payments/fee-preview`, `/api/v1/payments`, `/api/v1/support/payments/{id}`).
3. Support both single CLI subcommands and an `interactive` demo menu, and auto-generate `Idempotency-Key` headers when paying.
4. Include automated unit tests in `Test/test_cli.py` using `httpx.MockTransport` and pass `ruff check`.

**Output Format:**
`cli.py` at repository root and `Test/test_cli.py`.

---

## EVT-P01 – Notifications and Reconciliation Workers (Hard Case 5)

**Author:** Mohamed Salah  
**Date:** 15/12/2026  
**Stage:** Phase 2 – Event-Driven Evolution  
**Tool:** Claude – Claude Sonnet 5.5

**Prompt:**

*(Translated from Arabic and organised in the log format. The required items come from the attached team plan.)*

Implement only Salah's part of the remaining Phase 2 work in the existing repository.

1. Separate Notifications and Reconciliation into an independent worker through the message broker.
2. Add the test for Hard Case #5 (SMS provider down when a payment completes).

Constraints:

- Do not change the work of Marina or Hady; anything added must be new.
- Create the required branch, review the changes before pushing, and push only (no merge).

**Result / Fixes:**

The existing outbox and event worker already created `PENDING` notification rows, so they were reused. Added a delivery worker (retried three times, then `UNDELIVERED`) and a reconciliation worker. One line in `settlement.py` now publishes `payment.unknown`. The new workers are declared in `docker-compose.override.yml`.

Ruff and the test suite passed, including the RabbitMQ integration test against a local broker. The Docker stack and SQL Server were not run.

Known limits: no real SMS or push gateway (a logging stand-in is used), one replica per worker is assumed, and the CSV settlement upload is still synchronous.


## CHG-P01 – ElectroCo API v2 Change Request

**Author:** Mohamed Salah  
**Date:** 15/12/2026  
**Stage:** Phase 2 – Change Request  
**Tool:** Claude – Claude Sonnet 5.5

**Prompt:**

*(Translated from Arabic and organised in the log format. The required items come from the attached team plan and the project brief.)*

Implement ElectroCo v2 in a separate branch and pull request.

1. New field names.
2. Amounts in piasters.
3. Every request signed with HMAC.

Constraints:

- Change only the ElectroCo integration, so the Git diff shows the change is isolated.
- Do not change the work of Marina or Hady.
- Review before pushing, and push only (no merge).

**Result / Fixes:**

The adapter, mock and configuration were updated; payment processing was not touched, and its end-to-end tests passed without edits. The brief gives no exact v2 contract, so the field names and signature format were chosen by the AI and documented in `Docs/electroco-v2.md`; they should be checked against any contract from the instructors.

Ruff and the test suite passed, and the adapter was tried against the mock running on a local server. The Docker stack and SQL Server were not run.

---

## PAT-P01 – Observer and Command Pattern Implementation

**Author:** Mohamed Salah  
**Date:** 16/12/2026  
**Stage:** Phase 2 – Design Patterns  
**Tool:** ChatGPT – GPT-6

**Prompt:**

Implement the missing Observer and Command behavior without changing payment settlement rules, wallet ledger operations, idempotency, or the transactional outbox boundary. The Observer must add its outbox record to the caller's active SQLAlchemy session so it commits or rolls back with the payment. The Command must wrap the biller's existing payment-status inquiry only; it must never resubmit a payment. Add focused tests and update the implementation map and architecture documentation.

**Result / Fixes:**

The first CI run failed on an unused test import, which was removed in a follow-up commit; the next run passed.


---

## DOC-P01 – Missing Architecture Documentation

**Author:** Mohamed Salah  
**Date:** 16/12/2026  
**Stage:** Phase 2 – Architecture Documentation  
**Tool:** Claude – Claude Sonnet 5.5

**Prompt:**

*(Translated from Arabic and organised in the log format. It followed a comparison of the repository with the team checklist.)*

Add the missing items to the existing branches.

**Result / Fixes:**

Added the pattern notes, ADR-004 and ADR-005 (both proposed until the team agrees), and the quality analysis. Performance is reported as not measured. The settlement CSV upload was left synchronous.
