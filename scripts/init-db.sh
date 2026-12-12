#!/bin/bash

set -e

echo "Waiting for SQL Server..."

until /opt/mssql-tools18/bin/sqlcmd \
    -C \
    -S sqlserver \
    -U sa \
    -P "$MSSQL_SA_PASSWORD" \
    -Q "SELECT 1" \
    -b > /dev/null 2>&1
do
    echo "SQL Server is not ready. Retrying..."
    sleep 5
done

echo "SQL Server is ready."

echo "Checking paylink_db..."

/opt/mssql-tools18/bin/sqlcmd \
    -C \
    -S sqlserver \
    -U sa \
    -P "$MSSQL_SA_PASSWORD" \
    -Q "IF DB_ID(N'paylink_db') IS NULL CREATE DATABASE paylink_db;" \
    -b

echo "Database paylink_db is ready."
