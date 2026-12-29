"""The AI advisor: offline fallback, what is sent to Gemini, and how its replies are used."""
import base64
import io
import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from udyog import ai, analysis
from udyog.api import create_app
from udyog.storage import Store

MAPPING = {k: k for k in ("date", "revenue", "expenses", "cash_received", "cash_paid")}


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(ai.time, "sleep", lambda seconds: None)

    def blocked(*args, **kwargs):
        raise AssertionError("tests must not call Gemini")
    monkeypatch.setattr(ai.urllib.request, "urlopen", blocked)


@pytest.fixture
def result(financials, config):
    csv = financials.assign(date=financials.date.dt.strftime("%Y-%m-%d")).to_csv(index=False).encode()
    return analysis.run("secret-file.csv", base64.b64encode(csv).decode(), MAPPING, {
        "opening_cash": 50000, "buffer": 10000, "loan": {"principal": 100000, "annual_rate": 12, "months": 12}}, config)


@pytest.fixture
def client(tmp_path, config):
    store = Store(tmp_path / "ai.sqlite", {**config["security"], "pbkdf2_iterations": 1000})
    client = TestClient(create_app(store))
    client.post("/api/auth/register", json={"username": "asha@example.com", "password": "long-password-1"})
    return client


def gemini(monkeypatch, reply):
    """Set a key and answer with `reply` (text, an exception, or a list of these, one for each call).

    Returns the captured requests."""
    sent, replies = [], list(reply) if isinstance(reply, list) else None

    def urlopen(request, timeout):
        sent.append(request)
        now = replies.pop(0) if replies is not None else reply
        if isinstance(now, Exception):
            raise now
        parts = [{"text": "private thinking", "thought": True}, {"text": now}]
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": parts}}]}).encode())
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    return sent


def http_error(code, body=b"{}"):
    return urllib.error.HTTPError("https://example.invalid", code, "error", {}, io.BytesIO(body))


def test_routes_require_login(client, result):
    client.post("/api/auth/logout")
    assert client.get("/api/ai/status").status_code == 401
    assert client.post("/api/ai/chat", json={"analysis": result, "question": "hi"}).status_code == 401
    assert client.post("/api/ai/recommendations", json={"analysis": result}).status_code == 401


def test_works_without_a_key(client, result):
    assert client.get("/api/ai/status").json() == {"enabled": False, "model": None}
    reply = client.post("/api/ai/chat", json={"analysis": result, "question": "What is the revenue forecast?"}).json()
    assert reply["source"] == "offline" and reply["notice"] is None and "projected at INR" in reply["answer"]
    tips = client.post("/api/ai/recommendations", json={"analysis": result}).json()
    assert tips["source"] == "offline" and len(tips["items"]) == len(result["alerts"])


@pytest.mark.parametrize("question,expected", [
    ("Why did profit change in June?", "From 2024-05 to 2024-06"),
    ("revenue in Mar 2023", "For 2023-03"),
    ("Why did profit change?", "From 2025-05 to 2025-06"),
    ("Will cash fall below my buffer?", "lowest projected cash"),
    ("What is my EMI?", "monthly EMI is INR"),
    ("Tell me a joke", "I can answer questions about"),
])
def test_offline_answers(result, question, expected):
    if "June" in question:  # the fixture ends in June 2025, so name the year before
        question = question.replace("June", "June 2024")
    assert expected in ai.chat(question, [], result, "INR")["answer"]


def test_chat_sends_figures_but_no_names_or_key_in_url(client, result, monkeypatch):
    sent = gemini(monkeypatch, "Profit rose in June 2025.")
    reply = client.post("/api/ai/chat", json={"analysis": result, "question": "Why?", "history": [
        {"question": "Earlier?", "answer": "Yes."}]}).json()
    assert reply == {"answer": "Profit rose in June 2025.", "source": "gemini", "notice": None}
    assert "test-key" not in sent[0].full_url and sent[0].get_header("X-goog-api-key") == "test-key"
    body = json.loads(sent[0].data)
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    text = sent[0].data.decode()
    assert "2025-06" in text and "secret-file" not in text and "asha" not in text


def test_recommendations_show_only_figures_the_app_calculated(result, monkeypatch):
    item = {"priority": "High", "title": "Protect cash", "action": "Call late payers.", "reason": "Cash is tight."}
    sent = gemini(monkeypatch, json.dumps({"recommendations": [
        {**item, "fact_ids": ["cash_baseline", "invented"]}, {**item, "fact_ids": ["invented"]}]}))
    reply = ai.recommend(result, "INR")
    assert reply["source"] == "gemini" and len(reply["items"]) == 1
    assert reply["items"][0]["evidence"] == [ai.facts(ai.read_analysis(result), "INR")["cash_baseline"]]
    assert json.loads(sent[0].data)["generationConfig"]["responseFormat"]["text"]["mimeType"] == "APPLICATION_JSON"


@pytest.mark.parametrize("failure,message", [
    (http_error(429), "usage limit"),
    (http_error(400, b'{"reason":"API_KEY_INVALID"}'), "API key"),
    (http_error(503), "very busy"),
    (http_error(400), "could not process"),
    (TimeoutError(), "could not be reached"),
    ("", "did not give an answer"),
])
def test_failures_fall_back_offline(result, monkeypatch, failure, message):
    gemini(monkeypatch, failure)
    reply = ai.chat("What is the revenue forecast?", [], result, "INR")
    assert reply["source"] == "offline" and message in reply["notice"] and "projected at" in reply["answer"]


def models(sent):
    return [r.full_url.split("/models/")[1].split(":")[0] for r in sent]


def test_a_busy_model_is_asked_again(result, monkeypatch):
    sent = gemini(monkeypatch, [http_error(503), http_error(500), "Profit rose."])
    assert ai.chat("Why?", [], result, "INR") == {"answer": "Profit rose.", "source": "gemini", "notice": None}
    assert models(sent) == [ai.DEFAULT_MODEL] * 3


@pytest.mark.parametrize("failures", [[http_error(503) for _ in range(3)], [http_error(429)], [TimeoutError()]])
def test_backup_model_answers_when_the_main_one_cannot(result, monkeypatch, failures):
    sent = gemini(monkeypatch, [*failures, "Profit rose."])
    assert ai.chat("Why?", [], result, "INR")["source"] == "gemini"
    assert models(sent) == [ai.DEFAULT_MODEL] * len(failures) + [ai.BACKUP_MODEL]


def test_a_rejected_key_is_not_retried(result, monkeypatch):
    sent = gemini(monkeypatch, http_error(403))
    assert "API key" in ai.chat("Why?", [], result, "INR")["notice"] and len(sent) == 1


def test_unusable_recommendations_fall_back(result, monkeypatch):
    gemini(monkeypatch, "not json")
    reply = ai.recommend(result, "INR")
    assert reply["source"] == "offline" and reply["items"] and "usable" in reply["notice"]


def test_per_user_limit(client, result, monkeypatch):
    sent = gemini(monkeypatch, "ok")
    ask = lambda: client.post("/api/ai/chat", json={"analysis": result, "question": "profit"}).json()["source"]
    assert [ask() for _ in range(9)] == ["gemini"] * 8 + ["offline"]
    assert len(sent) == 8


@pytest.mark.parametrize("bad", [{}, {"forecasts": {}}, {"forecasts": {"revenue": {"actual": []}}}, {"forecasts": 3}])
def test_bad_analysis_is_rejected(client, bad):
    r = client.post("/api/ai/chat", json={"analysis": bad, "question": "profit"})
    assert r.status_code == 400 and "Run an analysis" in r.json()["detail"]


def test_money_uses_indian_grouping():
    assert [ai.money(v, "INR") for v in (0, 999, 1234567, -100000)] == ["INR 0", "INR 999", "INR 12,34,567", "-INR 1,00,000"]
