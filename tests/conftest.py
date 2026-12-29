from copy import deepcopy
import os

import numpy as np
import pandas as pd
import pytest

from udyog.config import load_config


@pytest.fixture
def config():
    return deepcopy(load_config())


@pytest.fixture
def financials():
    # Deterministic synthetic fixture, used only in automated tests.
    t = np.arange(42)
    return pd.DataFrame({"date": pd.date_range("2022-01-01", periods=len(t), freq="MS"),
        "revenue": 100000 + 2000 * t + np.sin(t * np.pi / 6) * 5000,
        "expenses": 70000 + 1200 * t + np.cos(t * np.pi / 6) * 2000,
        "cash_received": 97000 + 1900 * t + np.sin(t * np.pi / 6) * 4000,
        "cash_paid": 72000 + 1100 * t + np.cos(t * np.pi / 6) * 1500})


@pytest.fixture(autouse=True)
def permanent_database(monkeypatch, request):
    """With TEST_DATABASE_URL set, run the web app's tests on Postgres too. Its tables are wiped each time."""
    url = os.environ.get("TEST_DATABASE_URL")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if not url or request.module.__name__ not in {"test_api", "test_reset", "test_tools", "test_ai", "test_schemes"}:
        yield
        return
    import psycopg
    from udyog.storage import Store
    with psycopg.connect(url, autocommit=True) as db:
        db.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    original, opened = Store.__init__, []

    def on_postgres(self, path, security, database_url=None):
        original(self, path, security, url)
        opened.append(self)
    monkeypatch.setattr(Store, "__init__", on_postgres)
    yield
    for store in opened:
        store.postgres.pool.close()
