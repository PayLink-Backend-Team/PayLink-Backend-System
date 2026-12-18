# PayLink Backend

![PayLink Banner](banner.png)

<p align="center">
  **A Digital Wallet & Bill Payment System**
  <br />
  A Python backend that allows customers to manage digital wallets and pay bills through multiple billers.
</p>

---

## 📌 About the Project

PayLink is a digital wallet and bill payment backend inspired by platforms like Fawry and Vodafone Cash.

It allows customers to:
- Create accounts and manage wallets.
- Top up their balances.
- Pay electricity, water, and mobile bills.
- Track transactions and payment status.
- Receive payment notifications.

The system uses a modular monolith architecture with asynchronous background processing.

## 🛠️ Tech Stack

| Category | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Database | Microsoft SQL Server, SQLAlchemy |
| Message Broker | RabbitMQ |
| Background Jobs | Python Workers |
| Billers | ElectroCo, AquaCo, TopUpNet |
| Deployment | Docker, Docker Compose |
| Testing | Pytest, Pytest-Cov |
| Code Quality | Ruff |
| CI/CD | GitHub Actions |

## 🏗️ Architecture Overview

PayLink consists of one main API, a database, background workers, a message broker, and three mock biller services.

```mermaid
flowchart TD
    Client --> API[FastAPI Application]
    API --> DB[(SQL Server)]
    API --> Billers[Mock Biller Services]
    API --> Outbox[SQL Outbox]
    Outbox --> Worker[Event Worker]
    Worker --> MQ[RabbitMQ]
    MQ --> Notification[Notification Worker]
    MQ --> Reconciliation[Reconciliation Worker]
```

## 🚀 Getting Started

### Prerequisites

- Docker Desktop
- Docker Compose V2

### Run the Project

**1. Create your environment file:**

```bash
cp .env.example .env
```

Set your `MSSQL_SA_PASSWORD` in the `.env` file before continuing.

**2. Start the complete system:**

```bash
docker compose up --build -d
```

That's it! Docker Compose starts the API, database, RabbitMQ, workers, and mock billers.

### Verify the Deployment

Open the following URLs:

| Service | URL |
|---|---|
| API Documentation | http://localhost:8000/docs |
| API Health Check | http://localhost:8000/health |

Check running containers:

```bash
docker compose ps
```

## 💳 Payment Flow

1. Customer submits a payment request.
2. PayLink validates the request and checks the limits.
3. The system calculates fees and reserves the required funds.
4. The payment is sent to the selected biller.
5. The system processes the biller's response.
6. The wallet and payment status are updated.
7. Events are published for background processing.

**Payment states:**

`Initiated → FundsHeld → SentToBiller → Completed / Failed / Unknown`

> ⚠️ An `Unknown` payment is not automatically refunded. Funds remain held until the biller's result is confirmed.

## 🧩 Supported Billers

| Biller | Service | Integration |
|---|---|---|
| ElectroCo | Electricity | REST / JSON |
| AquaCo | Water | SOAP / XML |
| TopUpNet | Mobile Top-up | REST / JSON + Callbacks |

ElectroCo also supports its updated API v2 integration with request signing and amount conversion.

## 🧪 Testing & Code Quality

Run the test suite:

```bash
pytest Test/ -v
```

Run tests with coverage:

```bash
pytest Test/ --cov=app --cov-report=term-missing
```

Run the linter:

```bash
ruff check app Test
```

The CI pipeline runs linting, tests, coverage checks, and Docker image builds.

**Coverage target:** At least 70% on domain logic.

## 📚 Documentation

Explore the project documentation for more details.

| Document | Description |
|---|---|
| [Requirements](Docs/Requirements.md) | Functional and non-functional requirements |
| [Deployment Guide](Docs/deployment.md) | Local deployment, services, health checks, and rollback |
| [Deployment Comparison](Docs/deployment-comparison.pdf) | Local deployment vs. cloud options |
| [Quality Analysis](Docs/quality-analysis.md) | Performance, reliability, and known limitations |
| [Prompt Log](Docs/prompt-log.md) | AI prompts, suggestions, and evaluation |
| [Pattern Implementation](Docs/design/pattern-implementation.md) | Design patterns and their implementation |
| [Database ERD](Docs/design/database-erd.mmd) | Database structure and relationships |
| [Domain Class Diagram](Docs/design/domain-class.mmd) | Domain classes and relationships |
| [Payment State Diagram](Docs/design/payment-state.mmd) | Payment lifecycle and state transitions |
| [Pay Bill Sequence](Docs/design/sequence-pay-bill.mmd) | Successful payment sequence |
| [Refund Sequence](Docs/design/sequence-refund.mmd) | Failed payment and refund sequence |
| [Use Case Diagram](Docs/design/use-case.mmd) | System actors and use cases |
| [ADR 001 - Biller Integration](Docs/adr/ADR-001-biller-integration-architecture.md) | Biller integration decisions |
| [ADR 002 - Event-Driven Architecture](Docs/adr/ADR-002-event-driven-architecture.md) | Event processing decisions |
| [ADR 003 - Reconciliation](Docs/adr/ADR-003-payment-reconciliation-and-reliability.md) | Payment reliability decisions |
| [ADR 004 - Architecture Style](Docs/adr/ADR-004-architecture-style.md) | Architecture selection |
| [ADR 005 - Data Ownership](Docs/adr/ADR-005-data-ownership.md) | Module and database ownership |

## 🔄 CI/CD Pipeline

GitHub Actions automates the following steps:

1. Install dependencies.
2. Run Ruff checks.
3. Run automated tests.
4. Generate coverage reports.
5. Build Docker images.
6. Deploy locally when the deployment conditions are met.
7. Run health checks.

See the [Deployment Guide](Docs/deployment.md) for deployment and rollback instructions.

## 📁 Project Structure

```text
PayLink-Backend-System/
│
├── app/
│   ├── core/
│   ├── models/
│   ├── modules/
│   └── workers/
│
├── mocks/
│   ├── electroco/
│   ├── aquaco/
│   └── topupnet/
│
├── Test/
├── Docs/
│   ├── adr/
│   └── design/
│
├── scripts/
├── .github/
│   └── workflows/
│
├── Dockerfile
├── docker-compose.yml
├── docker-compose.override.yml
├── cli.py
├── requirements.txt
└── README.md

---

**Built with Python, FastAPI, Docker, and RabbitMQ.**