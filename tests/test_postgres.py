"""The permanent database. The tests that need a server run only when TEST_DATABASE_URL is set."""
from concurrent.futures import ThreadPoolExecutor
import os

from fastapi.testclient import TestClient
import pytest

pytest.importorskip("psycopg")
from udyog.api import create_app
from udyog.postgres import clean_url
from udyog.storage import Store

URL = os.environ.get("TEST_DATABASE_URL")
needs_server = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


def test_connection_string_as_copied():
    url = "postgresql://u:p@host/db?sslmode=require"
    assert clean_url(f"psql '{url}'\n") == clean_url(f' "{url}" ') == clean_url(url) == url


def test_errors_never_show_the_password():
    with pytest.raises(RuntimeError) as bad:
        clean_url("host=x password=hunter2")
    assert "hunter2" not in str(bad.value)


def test_site_starts_while_the_database_is_unreachable(monkeypatch, caplog):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:hunter2@127.0.0.1:1/db")
    app = create_app()
    client = TestClient(app)
    assert client.get("/api/health").json() == {"status": "ok", "accounts": "database not reached yet"}
    client.cookies.set("udyog_session", "token")
    response = client.get("/api/auth/me")
    assert response.status_code == 503 and "set-cookie" not in response.headers  # stay signed in
    assert "hunter2" not in caplog.text + response.text
    app.state.store.postgres.pool.close()


@pytest.fixture
def security(config):
    import psycopg
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    return {**config["security"], "pbkdf2_iterations": 1000}


@needs_server
def test_account_and_work_survive_a_restart(security):
    first = Store(None, security, URL)
    user = first.register("asha@example.com", "123456")
    business = first.create_business(user, "Asha 100% ?\x00")
    run = first.save_run(user, business, "Run", "d", {"a": 1}, {})
    token = first.create_session(user)
    first.postgres.pool.close()

    again = Store(None, security, URL)
    assert again.login("asha@example.com", "123456")[0]["id"] == user
    assert again.session_user(token)["username"] == "asha@example.com"
    assert again.businesses(user) == [{"id": business, "name": "Asha 100% ?"}]
    assert again.load_run(user, business, run) == {"a": 1}
    again.postgres.pool.close()


@needs_server
def test_parallel_guesses_cannot_pass_the_login_limit(security):
    store = Store(None, {**security, "login_max_attempts": 3}, URL)
    store.register("asha@example.com", "123456")
    with ThreadPoolExecutor(8) as pool:
        errors = list(pool.map(lambda _: store.login("asha@example.com", "wrong!")[1], range(12)))
    assert sum(e.startswith("Incorrect") for e in errors) == 3
    store.postgres.pool.close()


@needs_server
def test_recovers_when_the_database_drops_connections(security):
    import psycopg
    store = Store(None, security, URL)
    store.register("asha@example.com", "123456")
    with psycopg.connect(URL, autocommit=True) as db:  # what happens when Neon goes to sleep
        db.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE pid<>pg_backend_pid() AND datname=current_database()")
    assert store.login("asha@example.com", "123456")[0]
    store.postgres.pool.close()


@needs_server
def test_sign_in_works_once_the_database_wakes(security, monkeypatch):
    import psycopg
    real, calls = psycopg.connect, []

    def asleep_at_first(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise psycopg.OperationalError("asleep")
        return real(*args, **kwargs)
    monkeypatch.setattr("udyog.postgres.psycopg.connect", asleep_at_first)
    store = Store(None, security, URL)
    assert store.kind == "database not reached yet"
    store.register("asha@example.com", "123456")
    assert store.kind == "permanent" and store.login("asha@example.com", "123456")[0]
    store.postgres.pool.close()


@needs_server
def test_server_reads_database_url(security, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", URL)
    app = create_app()
    assert TestClient(app).get("/api/health").json()["accounts"] == "permanent"
    app.state.store.postgres.pool.close()
