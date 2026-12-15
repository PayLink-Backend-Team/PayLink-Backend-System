# Local deployment, checks, and rollback

## Start the full stack

Prerequisites: Docker Desktop and Docker Compose v2. In the repository root, create `.env` from `.env.example` and configure a strong local SQL Server password, a RabbitMQ username, and a strong RabbitMQ password. Compose requires these values and does not contain default credentials.

```powershell
Copy-Item .env.example .env
# Edit .env before starting.
docker compose up --build
```

The stack contains FastAPI, SQL Server, the one-shot database initializer, RabbitMQ, the event worker, the notification worker, the reconciliation worker, ElectroCo, AquaCo, TopUpNet, and the TopUpNet callback receiver. The notification and reconciliation workers are added by `docker-compose.override.yml`, which Docker Compose loads automatically. API and workers use the internal `sqlserver` hostname for SQL Server; broker consumers connect to `rabbitmq`. Mocks are addressable by their Compose service names on the internal network.

ElectroCo requests are signed with `ELECTROCO_HMAC_SECRET`, which the API, the reconciliation worker and the ElectroCo mock must share. Compose falls back to a local development value; set your own in `.env` for any other environment.

## Health and verification

```powershell
docker compose ps
Invoke-RestMethod http://localhost:8000/health
docker compose logs --tail 100 api event-worker rabbitmq
```

The API is available on port 8000, its OpenAPI UI at `/docs`; RabbitMQ management is exposed on port 15672. SQL Server and RabbitMQ use container health checks. The API check verifies process health and does not independently verify the database. The worker starts after SQL Server initialization, API migrations, and RabbitMQ health. Mock billers have HTTP health checks.

The worker health check verifies that it can open a TCP connection to RabbitMQ from inside its container. It does not prove that the worker is processing messages; inspect `docker compose logs event-worker` and verify notification rows for message-processing results.

SQL Server and RabbitMQ state use named persistent volumes. `docker compose down` stops containers and retains data. Do not use `docker compose down --volumes` unless intentionally deleting local database and broker data.

## Event processing and worker responsibilities

The payment orchestrator records payment state changes and transactional outbox events in the same SQL transaction. The event worker publishes committed outbox rows to RabbitMQ using publisher confirms and persistent messages.

- `event-worker`: publishes outbox rows and consumes `paylink.notifications`. It creates idempotent `PENDING` SMS and PUSH notification rows; it does not call an external delivery gateway.
- `notification-worker`: polls the SQL notification table every `NOTIFICATION_RETRY_SECONDS` (default `30`) and calls the configured provider. The current `LoggingProvider` is a local stand-in that logs the message and masks all but the last four phone digits. A failed notification gets one initial attempt and up to three additional attempts before it becomes `UNDELIVERED`. Use `NOTIFICATION_DOWN_CHANNELS=SMS` to simulate an SMS provider outage.
- `reconciliation-worker`: consumes `payment.unknown` from `paylink.reconciliation` and processes due status inquiries. The initial inquiry is immediate; subsequent retries occur after 1, 5, and 15 minutes. The worker queries the existing biller transaction and never resubmits the payment.

This is a deliberate two-stage notification pipeline: RabbitMQ delivery is acknowledged after the notification intent is committed to SQL Server, while delivery retries are managed from the durable notification table. The notification delivery worker is therefore a database poller, not a direct RabbitMQ consumer.

## Health and log checks for background workers

The event worker has a TCP-based RabbitMQ health check; that check proves broker reachability, not successful message processing. The notification and reconciliation workers currently have Compose health checks disabled, so check that their containers are running and inspect their logs:

```powershell
docker compose ps
docker compose logs --tail 100 event-worker notification-worker reconciliation-worker
```

A running container does not by itself prove that a message was processed. Verify the relevant notification status or payment status in the database when testing end-to-end behavior.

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

## Remaining implementation and verification limits

- `LoggingProvider` is a local logging stand-in. Production SMS and push gateway integrations, provider credentials, and delivery receipts are not implemented.
- The TopUpNet callback endpoint validates the payment, biller, amount, and duplicate callback reference, but it does not currently authenticate the callback with a provider signature or shared-secret check. Do not expose it as a production webhook until the provider authentication contract is agreed and implemented.
- CI uses SQLite for the application test suite by default and a temporary RabbitMQ service for broker tests. This does not prove that the full stack starts correctly against SQL Server on the deployment runner; verify the complete Compose deployment and inspect `db-init` logs after merge.
- Confirm authentication and role-based authorization against the complete Phase 2 assignment brief before treating protected operations as production-ready.
- The ElectroCo API v2 contract was developed against the project's mock ([details](electroco-v2.md)) and must be checked against the instructor or vendor contract.

The Phase 2 assignment brief sections 3.4, 4.2, and 4.6 were not included in this repository. `PayLink_Phase1_Report.pdf` is a Phase 1 report, so those exact sections cannot be verified from the checked-in materials. The team should provide the Phase 2 brief and verify the remaining requirements against it.
