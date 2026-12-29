from fastapi.testclient import TestClient
import pytest

from udyog.api import create_app
from udyog.storage import Store


@pytest.fixture
def client(tmp_path, config):
    store = Store(tmp_path / "api.sqlite", {**config["security"], "pbkdf2_iterations": 1000, "login_max_attempts": 3})
    return TestClient(create_app(store))


def test_register_sets_httponly_cookie_and_me(client):
    r = client.post("/api/auth/register", json={"username": "Alice@example.com", "password": "long-password-1"})
    assert r.status_code == 201 and r.json()["user"]["username"] == "alice@example.com"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["user"]["username"] == "alice@example.com"


def test_weak_password_and_duplicate_rejected(client):
    assert client.post("/api/auth/register", json={"username": "bob@example.com", "password": "short"}).status_code == 400
    ok = {"username": "bob@example.com", "password": "long-password-2"}
    assert client.post("/api/auth/register", json=ok).status_code == 201
    assert client.post("/api/auth/register", json=ok).status_code == 400


def test_login_logout_and_lockout(client):
    client.post("/api/auth/register", json={"username": "carol@example.com", "password": "long-password-3"})
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    for _ in range(3):
        assert client.post("/api/auth/login", json={"username": "carol@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "carol@example.com", "password": "long-password-3"}).status_code == 429


def test_logout_invalidates_server_side(client):
    client.post("/api/auth/register", json={"username": "dave@example.com", "password": "long-password-4"})
    token = client.cookies.get("udyog_session")
    client.post("/api/auth/logout")
    client.cookies.set("udyog_session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_workspace_routes_require_login_and_isolate_users(client, tmp_path, config):
    assert client.get("/api/businesses").status_code == 401
    client.post("/api/auth/register", json={"username": "erin@example.com", "password": "long-password-5"})
    biz = client.post("/api/businesses", json={"name": "Shop"}).json()["id"]
    assert client.post("/api/businesses", json={"name": "Shop"}).status_code == 400
    run = client.post(f"/api/businesses/{biz}/runs", json={"label": "r", "digest": "d", "payload": {"a": 1}, "summary": {}})
    assert run.status_code == 201
    assert client.get(f"/api/businesses/{biz}/runs/{run.json()['id']}").json()["payload"] == {"a": 1}
    assert client.put(f"/api/businesses/{biz}/reviews",
                      json={"reviews": [{"row_id": "1", "decision": "Valid"}]}).status_code == 200
    assert client.get(f"/api/businesses/{biz}/reviews").json()["reviews"]["1"]["decision"] == "Valid"
    assert client.put(f"/api/businesses/{biz}/reviews",
                      json={"reviews": [{"row_id": "1", "decision": "Bogus"}]}).status_code == 400

    other = TestClient(client.app)
    other.post("/api/auth/register", json={"username": "frank@example.com", "password": "long-password-6"})
    assert other.get(f"/api/businesses/{biz}/runs").status_code == 404
    assert other.get("/api/businesses").json()["businesses"] == []


def _csv_b64(financials):
    import base64
    return base64.b64encode(financials.assign(date=financials.date.dt.strftime("%Y-%m-%d")).to_csv(index=False).encode()).decode()


def test_analysis_requires_login(client, financials):
    assert client.post("/api/analysis/preview", json={"filename": "a.csv", "content_b64": _csv_b64(financials)}).status_code == 401


def test_analysis_preview_and_run(client, financials):
    client.post("/api/auth/register", json={"username": "erin@example.com", "password": "long-password-5"})
    file = {"filename": "a.csv", "content_b64": _csv_b64(financials)}
    preview = client.post("/api/analysis/preview", json=file).json()
    assert preview["suggested_mapping"] == {"cash_received": "cash_received", "cash_paid": "cash_paid",
                                            "date": "date", "revenue": "revenue", "expenses": "expenses"}
    body = {**file, "mapping": preview["suggested_mapping"], "options": {
        "opening_cash": 50000, "buffer": 10000, "loan": {"principal": 100000, "annual_rate": 12, "months": 12}}}
    result = client.post("/api/analysis/run", json=body).json()
    assert result["ok"], result
    assert result["period"]["months"] == 42
    assert set(result["forecasts"]) == {"revenue", "expenses", "cash_received", "cash_paid"}
    assert len(result["forecasts"]["revenue"]["forecast"]) == 6
    assert "With loan" in result["cash"]["projections"] and result["loan"]["emi"] > 0


def test_analysis_reports_validation_errors(client, financials):
    client.post("/api/auth/register", json={"username": "frank@example.com", "password": "long-password-6"})
    file = {"filename": "a.csv", "content_b64": _csv_b64(financials)}
    result = client.post("/api/analysis/run", json={**file, "mapping": {"date": "date"}, "options": {}}).json()
    assert result["ok"] is False and result["errors"]


def test_dead_session_cookie_is_cleared(client):
    # Otherwise the web app keeps redirecting /login back to an empty dashboard.
    client.cookies.set("udyog_session", "erased")
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert 'udyog_session=""' in response.headers["set-cookie"] and "Max-Age=0" in response.headers["set-cookie"]


def test_sign_in_error_is_the_same_for_every_address(client, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    client.post("/api/auth/register", json={"username": "asha@example.com", "password": "123456"})
    known, unknown = (client.post("/api/auth/login", json={"username": u, "password": "wrong-one"})
                      for u in ("asha@example.com", "nobody@example.com"))
    assert known.status_code == unknown.status_code == 401 and known.json() == unknown.json()
    assert known.json()["detail"].startswith("Incorrect email or password.")
