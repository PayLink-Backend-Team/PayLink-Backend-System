import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.core.database import Base, get_db
from app.main import app

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
IS_SQLSERVER_TEST = TEST_DATABASE_URL.startswith("mssql")

if IS_SQLSERVER_TEST:
    if "test" not in TEST_DATABASE_URL.lower():
        raise RuntimeError(
            "Refusing to run integration tests against a non-test database. "
            "TEST_DATABASE_URL must target a dedicated test database (e.g., paylink_test)."
        )
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
else:
    _tmp_sqlite = os.path.join(tempfile.gettempdir(), "paylink_unit_test.db")
    engine = create_engine(
        f"sqlite:///{_tmp_sqlite}",
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=NullPool,
    )

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def session_factory():
    Base.metadata.create_all(bind=engine)
    try:
        yield TestingSessionLocal
    finally:
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(session_factory):
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client(session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
