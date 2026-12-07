"""Testene kjører mot en egen database (<POSTGRES_DB>_test) i samme Postgres.

Databasen opprettes hvis den mangler, tømmes og bygges på nytt fra modellene,
og fylles så med startdata. Utviklingsdatabasen røres aldri.
"""

import os
import tempfile

from avvik_banenor import config

_base = config.settings
TEST_DB = f"{_base.postgres_db}_test"
# Må skje før avvik_banenor.db (databasemotoren) importeres.
os.environ["POSTGRES_DB"] = TEST_DB
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="avvik-test-uploads-")
config.settings = config.Settings()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from avvik_banenor import models  # noqa: E402,F401
from avvik_banenor.db import Base, SessionLocal, engine  # noqa: E402
from avvik_banenor.main import app  # noqa: E402
from avvik_banenor.seed import seed  # noqa: E402


def _ensure_database() -> None:
    admin_url = _base.database_url.rsplit("/", 1)[0] + "/postgres"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def database():
    assert engine.url.database == TEST_DB, "Refusing to run tests against the dev database"
    _ensure_database()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, rolle: str, passord: str = "passord"):
    return client.post(
        "/login",
        data={"epost": f"{rolle}@test.no", "passord": passord},
        follow_redirects=False,
    )
