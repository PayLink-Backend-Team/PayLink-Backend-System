# Local deployment, checks, and rollback

## Start the full stack

Prerequisites: Docker Desktop and Docker Compose v2. In the repository root, create `.env` from `.env.example` and configure a strong local SQL Server password, a RabbitMQ username, and a strong RabbitMQ password. Compose requires these values and does not contain default credentials.

```powershell
Copy-Item .env.example .env
# Edit .env before starting.
docker compose up --build
```

The stack contains FastAPI, SQL Server, the one-shot database initializer, RabbitMQ, the event worker, ElectroCo, AquaCo, TopUpNet, and the TopUpNet callback receiver. API and worker use the internal `sqlserver` hostname for SQL Server and `rabbitmq` for the broker. Mocks are addressable by their Compose service names on the internal network.

## Health and verification

```powershell
docker compose ps
Invoke-RestMethod http://localhost:8000/health
docker compose logs --tail 100 api event-worker rabbitmq
```

The API is available on port 8000, its OpenAPI UI at `/docs`; RabbitMQ management is exposed on port 15672. SQL Server and RabbitMQ use container health checks. The API check verifies process health and does not independently verify the database. The worker starts after SQL Server initialization, API migrations, and RabbitMQ health. Mock billers have HTTP health checks.

The worker health check verifies that it can open a TCP connection to RabbitMQ from inside its container. It does not prove that the worker is processing messages; inspect `docker compose logs event-worker` and verify notification rows for message-processing results.

SQL Server and RabbitMQ state use named persistent volumes. `docker compose down` stops containers and retains data. Do not use `docker compose down --volumes` unless intentionally deleting local database and broker data.

## Event processing limits

The payment orchestrator stores completed and rejected outcomes and corresponding outbox events atomically. The worker publishes events with RabbitMQ publisher confirmation and persistent delivery. Duplicate notification events are safe: notification rows use stable IDs based on payment and channel. At this stage the worker records SMS and push notification intents as `PENDING`; delivery provider adapters and delivery retries are not implemented. A reconciliation queue is declared for `payment.unknown`, but no current payment path emits that event and there is no biller status adapter. The existing settlement CSV endpoint reconciles synchronously.

## CI checks

GitHub Actions runs checks on every push and pull request. It starts a temporary RabbitMQ service, lints application, worker, migration, and test code; runs the full test suite including a broker-backed outbox-to-notification integration test; enforces at least 70% line coverage for the configured domain modules; reports/uploads coverage; validates Compose; and builds the API/worker and mock images. On main, a self-hosted runner then deploys the stack with Compose and checks service health.

Run the same checks locally:

```powershell
python -m pip install -r requirements.txt
python -m ruff check app alembic Test
python -m pytest -v --cov=app.modules.accounts_wallet.service --cov=app.modules.fees_commissions --cov=app.modules.fraud_checks --cov=app.modules.payment_processing.service --cov=app.modules.payment_processing.state_machine --cov=app.modules.reconciliation.service --cov-fail-under=70 --cov-report=term-missing --cov-report=xml --cov-report=html Test
```

## Rollback

1. Find the last known working revision with `git log --oneline`.
2. Check it out with `git switch --detach <PREVIOUS_COMMIT>`.
3. Rebuild and start the prior code with `docker compose up --build -d --remove-orphans`.
4. Check `docker compose ps`, review logs, and call `http://localhost:8000/health`.

The persistent volumes are retained during this process. Alembic schema changes are not automatically reversed when application code is rolled back. Back up SQL Server before upgrading and restore a compatible backup if required. Broker state also persists in `rabbitmq_data`; remove it only when intentionally discarding queued messages.

## Requirements still awaiting implementation

The repository's requirements document and accepted ADRs describe additional Phase 2 work that is not present in the code: payment calls to biller adapters, uncertain payment outcomes and status queries, callbacks, provider-backed notification delivery and retries, scheduled reconciliation, and authenticated/authorized protected operations. The Phase 2 assignment brief sections 3.4, 4.2, and 4.6 were not included in this repository; `PayLink_Phase1_Report.pdf` is a Phase 1 report, so those exact sections cannot be verified from the checked-in materials. The team should provide the Phase 2 brief and implement/verify those remaining product requirements against it.
