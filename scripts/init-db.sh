#!/usr/bin/env bash
set -Eeuo pipefail

SQLCMD="/opt/mssql-tools18/bin/sqlcmd"
SERVER="sqlserver"
DATABASE="paylink_db"

log() {
    printf '[db-init] %s\n' "$*"
}

fail() {
    local status=$?
    log "Initialization failed at line ${BASH_LINENO[0]:-unknown} (exit ${status})."
    exit "$status"
}
trap fail ERR

if [[ -z "${MSSQL_SA_PASSWORD:-}" ]]; then
    log "MSSQL_SA_PASSWORD is not set."
    exit 1
fi

if [[ ! -x "$SQLCMD" ]]; then
    log "sqlcmd was not found or is not executable: $SQLCMD"
    exit 1
fi

log "Waiting for SQL Server at $SERVER..."
ready=false
for attempt in {1..60}; do
    if "$SQLCMD" -C -S "$SERVER" -U sa -P "$MSSQL_SA_PASSWORD" \
        -b -V 11 -r 1 -Q "SET NOCOUNT ON; SELECT 1;" >/dev/null; then
        ready=true
        break
    fi
    log "SQL Server is not ready (attempt $attempt/60); retrying in 5 seconds."
    sleep 5
done

if [[ "$ready" != true ]]; then
    log "SQL Server did not become ready within 5 minutes."
    exit 1
fi

log "SQL Server is ready. Ensuring database [$DATABASE] exists..."
"$SQLCMD" -C -S "$SERVER" -U sa -P "$MSSQL_SA_PASSWORD" \
    -b -V 11 -r 1 -Q "
        SET NOCOUNT ON;
        IF DB_ID(N'$DATABASE') IS NULL
        BEGIN
            CREATE DATABASE [$DATABASE];
        END;
        SELECT name FROM sys.databases WHERE name = N'$DATABASE';
    "

exists=$("$SQLCMD" -C -S "$SERVER" -U sa -P "$MSSQL_SA_PASSWORD" \
    -h -1 -W -b -V 11 -r 1 \
    -Q "SET NOCOUNT ON; SELECT DB_ID(N'$DATABASE');" | tr -d '[:space:]')

if [[ -z "$exists" || "$exists" == "NULL" ]]; then
    log "Database [$DATABASE] was not found after the create operation."
    exit 1
fi

log "Database [$DATABASE] is ready (database_id=$exists)."
