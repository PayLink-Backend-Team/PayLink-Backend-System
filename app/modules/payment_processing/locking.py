import threading
from contextlib import nullcontext

from sqlalchemy.orm import Session

# Used ONLY for SQLite unit tests (SQL Server uses WITH (UPDLOCK, ROWLOCK))
_SQLITE_ONLY_LOCK = threading.Lock()


def transaction_guard(db: Session):
    dialect_name = db.bind.dialect.name if db.bind else ""
    return _SQLITE_ONLY_LOCK if dialect_name == "sqlite" else nullcontext()
