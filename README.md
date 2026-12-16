# PayLink Backend

PayLink is a FastAPI modular monolith backed by SQL Server. The API handles account, wallet, biller catalog, payment, support, and CSV settlement reconciliation requests. ElectroCo, AquaCo, and TopUpNet are local mock services. RabbitMQ and an event worker provide durable asynchronous processing around the existing payment flow.

## Architecture and events

Payment state changes and their outbox events are committed in the same SQL transaction. The Observer-based event subject delegates outbox persistence to `OutboxEventObserver`; the outbox publisher then sends confirmed records to the durable RabbitMQ topic exchange `paylink.events`.

The event worker publishes outbox records and consumes the `paylink.notifications` queue. For `payment.completed` and `payment.failed`, it creates idempotent `PENDING` SMS and PUSH records in SQL Server. A separate notification worker polls those records and applies one initial delivery attempt plus up to three retries. The current `LoggingProvider` is a local stand-in that writes to application logs; it is not a live SMS or push gateway. Set `NOTIFICATION_DOWN_CHANNELS=SMS` to simulate an SMS outage, and `NOTIFICATION_RETRY_SECONDS` to change the polling interval (default: 30 seconds).

The reconciliation worker consumes `payment.unknown` events and queries the existing biller payment status. It performs an immediate inquiry followed by retries after 1, 5, and 15 minutes. It never resubmits an uncertain payment; customer funds remain held until a definitive result is received. The `RetryPaymentCommand` encapsulates that status inquiry.

The payment orchestrator calls the selected biller adapter, and the TopUpNet callback endpoint supports asynchronous settlement. The existing CSV settlement upload remains synchronous. See [design-pattern implementation](Docs/design/pattern-implementation.md) for the code mapping and implementation caveats.

## Local startup

Install Docker Desktop with Compose v2. Copy `.env.example` to `.env`, then set strong local values for `MSSQL_SA_PASSWORD` and `RABBITMQ_PASSWORD` (and choose a local `RABBITMQ_USER`). Do not commit `.env` or use production credentials locally.

```powershell
Copy-Item .env.example .env
# Edit .env and set the three local credentials above.
docker compose up --build
```

The stack includes the API, SQL Server, database initializer, RabbitMQ, event worker, all three mock billers, and the TopUpNet callback test receiver. API docs are at <http://localhost:8000/docs>, API health at <http://localhost:8000/health>, and RabbitMQ management at <http://localhost:15672>.

## Health and service checks

```powershell
docker compose ps
Invoke-RestMethod http://localhost:8000/health
docker compose logs --tail 100 api event-worker rabbitmq
```

Compose waits for SQL Server and RabbitMQ health checks, database initialization, and API migrations before starting the worker. SQL Server data persists in `sqlserver_data`; RabbitMQ data persists in `rabbitmq_data`. `/health` checks API process health; inspect Compose health for SQL Server and RabbitMQ separately. Mocks have individual HTTP health checks.

## CI and tests

GitHub Actions runs on every push and pull request. It starts a temporary RabbitMQ service, lints the application, workers, migrations, and tests, runs the full pytest suite including a real outbox-to-broker-to-worker integration test with domain line coverage enforced at 70%, reports and uploads coverage, validates Compose configuration, and builds the API/worker and mock images. On main, a self-hosted runner then deploys the stack with Docker Compose and checks service health.

```powershell
python -m pip install -r requirements.txt
python -m ruff check app alembic Test
python -m pytest -v --cov=app.modules.accounts_wallet.service --cov=app.modules.fees_commissions --cov=app.modules.fraud_checks --cov=app.modules.payment_processing.service --cov=app.modules.payment_processing.state_machine --cov=app.modules.reconciliation.service --cov-fail-under=70 --cov-report=term-missing --cov-report=xml --cov-report=html Test
```

Tests use SQLite by default. To run SQL Server integration tests, set `TEST_DATABASE_URL` to a dedicated test database; the fixtures refuse a database whose name does not contain `test`.

## Rollback

Use `git log --oneline` to find the previous working commit, then check it out and rebuild:

```powershell
git switch --detach <PREVIOUS_COMMIT>
docker compose up --build -d --remove-orphans
docker compose ps
Invoke-RestMethod http://localhost:8000/health
```

The normal rollback retains both data volumes. Application rollback does not reverse database migrations. Back up SQL Server before schema changes and restore a compatible backup if the previous application version cannot use the migrated schema. `docker compose down --volumes` deletes persistent local data and is not a rollback command. See [deployment and rollback](Docs/deployment.md).
