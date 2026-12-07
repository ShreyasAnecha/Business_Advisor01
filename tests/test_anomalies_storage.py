from copy import deepcopy
import sqlite3

import numpy as np
import pandas as pd
import pytest

from udyog.anomalies import screen_transactions, reviewed_metrics
from udyog.data import validate_transactions
from udyog.storage import Store
from udyog.ocr import invoice_candidates


def test_no_transactions_produces_no_results(config):
    out, _ = screen_transactions(pd.DataFrame(), config["anomaly"])
    assert out.empty


def test_small_batch_duplicate_check_only(config):
    raw = pd.DataFrame({"amount": [100, 100, 500], "id": ["A", "A", "B"]})
    validated = validate_transactions(raw, {"amount": "amount", "transaction_id": "id"})
    out, _ = screen_transactions(validated.data, config["anomaly"])
    assert out.flagged.tolist() == [True, True, False]
    assert out.unusualness_percentile.isna().all()


def test_multifeature_screening_detects_extreme_debit(config):
    rng = np.random.default_rng(8)
    raw = pd.DataFrame({"amount": [*rng.normal(100, 3, 99), -1000000], "vendor": ["regular"] * 99 + ["new"]})
    validated = validate_transactions(raw, {"amount": "amount", "vendor": "vendor"})
    out, _ = screen_transactions(validated.data, config["anomaly"])
    assert out.iloc[-1].flagged
    assert out.iloc[-1].unusualness_percentile > 95


def test_owner_isolation_password_hash_and_login_lock(tmp_path, config):
    security = {**config["security"], "pbkdf2_iterations": 1000, "login_max_attempts": 2}
    store = Store(tmp_path / "test.sqlite", security)
    alice = store.register("alice", "long-password-1")
    bob = store.register("bob", "long-password-2")
    business = store.create_business(alice, "Business A")
    run = store.save_run(alice, business, "test", "digest", {"value": 42}, {"profit": 1})
    assert store.load_run(alice, business, run) == {"value": 42}
    for action in [lambda: store.runs(bob, business), lambda: store.load_run(bob, business, run),
        lambda: store.save_run(bob, business, "x", "y", {}, {}), lambda: store.reviews(bob, business),
        lambda: store.save_reviews(bob, business, [])]:
        with pytest.raises(PermissionError):
            action()
    with store.connection() as db:
        row = db.execute("SELECT digest,salt FROM users WHERE id=?", (alice,)).fetchone()
        assert row["digest"] != "long-password-1" and len(row["salt"]) == 64
    assert store.login("alice", "long-password-1")[0]["id"] == alice
    assert store.login("bob", "wrong")[0] is None
    assert store.login("bob", "wrong")[0] is None
    assert "Too many" in store.login("bob", "long-password-2")[1]


def test_review_persistence_and_subset_metrics(tmp_path, config):
    store = Store(tmp_path / "test.sqlite", {**config["security"], "pbkdf2_iterations": 1000})
    user = store.register("owner", "long-password-3")
    business = store.create_business(user, "Shop")
    store.save_reviews(user, business, [{"row_id": "abc", "decision": "Valid", "notes": "checked"}])
    assert store.reviews(user, business)["abc"]["notes"] == "checked"
    screened = pd.DataFrame({"row_id": ["a", "b", "c"], "flagged": [True, True, False]})
    result = reviewed_metrics(screened, {"a": "Confirmed anomaly", "b": "Valid", "c": "Confirmed anomaly"})
    assert result["Precision"] == 0.5 and result["Recall"] == 0.5


def test_invoice_fields_remain_unknown_without_evidence():
    assert invoice_candidates("hello world")["amount"] is None
    result = invoice_candidates("Invoice No: INV-42\nDue Date: 15/10/2026\nSubtotal: 1,000\nGrand Total: INR 1,180.00")
    assert result["amount"] == 1180 and result["invoice_id"] == "INV-42"
    assert result["due_date"] == "2026-10-15"
