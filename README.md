# PayLink Backend

## Start the local stack

Prerequisites: Docker Desktop with Docker Compose v2. Copy the example settings, then replace `MSSQL_SA_PASSWORD` in `.env` with a strong SQL Server password before starting. Use a URL-safe password (letters, digits, and `_` or `-`) because the same value is placed in the SQLAlchemy connection URL.

```powershell
Copy-Item .env.example .env
```

Edit `.env`, then start the API, SQL Server, and three mock billers:

```powershell
docker compose up --build -d
```

The API is available at <http://localhost:8000>; its health endpoint is <http://localhost:8000/health> and OpenAPI docs are at <http://localhost:8000/docs>. The mocks are available to other containers on port 8000 at Compose hostnames `electroco`, `aquaco`, and `topupnet`. The TopUpNet callback test receiver is available at `topupnet-callback-receiver:8000`. The current API does not yet call the biller mocks or receive their callbacks.

## Common commands

```powershell
# Inspect service state and health
docker compose ps

# Check the API endpoint from Windows PowerShell
Invoke-RestMethod http://localhost:8000/health

# Execute a database query using the API container's configured connection
docker compose exec api python -c "from sqlalchemy import text; from app.core.database import engine; print(engine.connect().execute(text('SELECT 1')).scalar())"

# Follow all service logs, or one service
docker compose logs -f
docker compose logs -f api

# Restart one service
docker compose restart api

# Rebuild images and apply the stack after code changes
docker compose up --build -d

# Stop containers; keep the SQL Server data volume
docker compose down

# Stop containers and delete local database data (destructive)
docker compose down --volumes
```

Compose starts SQL Server first and waits for its health check. The one-shot `db-init` service creates `paylink_db` if needed and exits successfully; only then does the API apply Alembic migrations and start Uvicorn. The database files persist in the `sqlserver_data` volume. The `/health` endpoint is a process health check and does not itself query SQL Server; check the `sqlserver` container health separately with `docker compose ps`.

## Test and lint

Tests use a temporary SQLite database by default. They do not use the local Compose database unless `TEST_DATABASE_URL` is explicitly set to a dedicated test database.

```powershell
python -m pip install -r requirements.txt
ruff check app Test
python -m pytest -v --cov=app.modules.accounts_wallet.service --cov=app.modules.fees_commissions --cov=app.modules.fraud_checks --cov=app.modules.payment_processing.service --cov=app.modules.payment_processing.state_machine --cov=app.modules.reconciliation.service --cov-fail-under=70 --cov-report=term-missing --cov-report=html Test
```

## Rollback and failed startup

To roll back application code, check out the previously working commit and run `docker compose up --build -d`. The database volume is retained, so migrations are not automatically reversed. Take a SQL Server backup before deploying schema changes; restore that backup if a migration must be rolled back. Do not use `docker compose down --volumes` as a rollback because it permanently deletes the local database volume.

If a service fails, inspect `docker compose ps` and `docker compose logs <service>`. Fix the reported configuration or image issue, then rerun `docker compose up --build -d`. The API exits if its Alembic migration fails, which keeps it from serving against an unprepared schema.

## Phase 2 components still needed

The repository has no message broker, background worker, or independent notification service, so Compose and CI do not create placeholder services for them. The payment implementation currently completes payments in its own database logic without calling the three biller mocks. The TopUpNet callback receiver is included as an existing test utility, but the API has no callback endpoint wired to it. Add and integrate these application components before they can be used as an end-to-end payment flow.

The GitHub Actions workflow deploys automatically only after a successful push to `main`. Before enabling that path, configure a GitHub self-hosted runner with Docker Compose access and add the SQL Server password as the repository secret `MSSQL_SA_PASSWORD`. Without that runner, the deployment job cannot run; without the secret, Compose will reject the deployment configuration.
