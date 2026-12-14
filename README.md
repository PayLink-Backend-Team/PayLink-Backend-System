# PayLink Backend

PayLink is a FastAPI modular monolith backed by SQL Server. The API handles account, wallet, biller catalog, payment, support, and CSV settlement reconciliation requests. ElectroCo, AquaCo, and TopUpNet are local mock services. RabbitMQ and an event worker provide durable asynchronous processing around the existing payment flow.

## Architecture and events

Payment state changes and their outbox events are committed in the same SQL transaction. The worker publishes confirmed outbox records to the durable `paylink.events` topic exchange. `payment.completed` and `payment.failed` events are routed to `paylink.notifications`; the worker creates idempotent pending SMS and push notification records. Delivery providers are not present, so pending records are not sent to customers yet. `paylink.reconciliation` is reserved for uncertain payment events; the current API has no biller status adapters or unknown payment outcome path to process such events.

The API preserves its current local payment behavior. It does not call the biller mocks yet. The existing CSV upload endpoint performs reconciliation synchronously.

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
