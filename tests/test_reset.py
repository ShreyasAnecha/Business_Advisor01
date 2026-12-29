import re
import time

from fastapi.testclient import TestClient
import pytest

from udyog import mailer
from udyog.api import create_app
from udyog.storage import Store

EMAIL, OLD, NEW = "asha@example.com", "first-1", "secnd2"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setenv("BREVO_API_KEY", "test-key")
    monkeypatch.setenv("MAIL_FROM", "owner@example.com")
    monkeypatch.setattr(mailer, "send", lambda to, subject, text: sent.append((to, text)) or True)
    return sent


@pytest.fixture
def client(tmp_path, config):
    client = TestClient(create_app(Store(tmp_path / "r.sqlite", {**config["security"], "pbkdf2_iterations": 1000})))
    assert client.post("/api/auth/register", json={"username": " Asha@Example.com ", "password": OLD}).status_code == 201
    return client


def code_in(outbox):
    return re.search(r"\b\d{6}\b", outbox[-1][1]).group()


def reset(client, code, password=NEW, email=EMAIL):
    return client.post("/api/auth/reset", json={"email": email, "code": code, "password": password})


def test_registration_needs_an_email_and_six_characters(client):
    post = lambda name, password: client.post("/api/auth/register", json={"username": name, "password": password}).status_code
    assert post("asha", "123456") == 400 and post("a b@example.com", "123456") == 400 and post("a@example", "123456") == 400
    assert post("b@example.com", "12345") == 400
    assert post("b@example.com", "123456") == 201


def test_reset_changes_the_password_and_signs_out_other_devices(client, outbox):
    assert client.post("/api/auth/forgot", json={"email": "ASHA@example.com"}).json() == {"ok": True}
    assert outbox[0][0] == EMAIL
    other = TestClient(client.app)
    code = code_in(outbox)
    assert reset(other, code, "12345").status_code == 400  # a short password does not use up the code
    assert reset(other, code).status_code == 200
    assert other.get("/api/auth/me").json()["user"]["username"] == EMAIL
    assert client.get("/api/auth/me").status_code == 401
    login = lambda p: client.post("/api/auth/login", json={"username": EMAIL, "password": p}).status_code
    assert login(OLD) == 401 and login(NEW) == 200
    assert reset(other, code, "third-3").status_code == 400  # a code works once


def test_unknown_email_gets_the_same_answer_and_no_mail(client, outbox):
    known = client.post("/api/auth/forgot", json={"email": EMAIL})
    unknown = client.post("/api/auth/forgot", json={"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert [to for to, _ in outbox] == [EMAIL]
    assert reset(client, "000000", email="nobody@example.com").status_code == 400


def test_five_wrong_guesses_block_the_code(client, outbox):
    client.post("/api/auth/forgot", json={"email": EMAIL})
    code = code_in(outbox)
    wrong = "111111" if code != "111111" else "222222"
    for _ in range(5):
        assert reset(client, wrong).status_code == 400
    assert reset(client, code).status_code == 400


def test_code_expires_and_is_stored_only_as_a_hash(client, outbox, monkeypatch):
    client.post("/api/auth/forgot", json={"email": EMAIL})
    code = code_in(outbox)
    with client.app.state.store.connection() as db:
        assert code not in map(str, tuple(db.execute("SELECT * FROM password_resets").fetchone()))
    now = time.time()
    monkeypatch.setattr("udyog.storage.time.time", lambda: now + 16 * 60)
    assert reset(client, code).status_code == 400


def test_repeat_requests_do_not_flood_the_inbox(client, outbox):
    for _ in range(4):
        assert client.post("/api/auth/forgot", json={"email": EMAIL}).status_code == 200
    assert len(outbox) == 1


def test_reset_says_when_email_is_not_set_up(client, monkeypatch):
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    assert client.post("/api/auth/forgot", json={"email": EMAIL}).status_code == 503


def test_brevo_request(monkeypatch):
    seen = {}

    class Reply:
        __enter__ = lambda self: self
        __exit__ = lambda self, *a: None

    def urlopen(request, timeout):
        seen.update(url=request.full_url, key=request.headers["Api-key"], body=request.data)
        return Reply()
    monkeypatch.setenv("BREVO_API_KEY", "k")
    monkeypatch.setenv("MAIL_FROM", "owner@example.com")
    monkeypatch.setattr(mailer.urllib.request, "urlopen", urlopen)
    assert mailer.send_reset_code(EMAIL, "123456", 15)
    assert seen["url"] == "https://api.brevo.com/v3/smtp/email" and seen["key"] == "k" and b"123456" in seen["body"]
