"""UI checks use synthetic fixtures only; no sample records are loaded by the app."""
from copy import deepcopy
import json

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from udyog.config import ROOT
from udyog.data import frame_records
from udyog.storage import Store


def click_label(at, label):
    next(button for button in at.button if button.label == label).click().run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def app_ready(tmp_path, monkeypatch, config, financials):
    db = tmp_path / "app.sqlite"
    monkeypatch.setenv("UDYOG_DB_PATH", str(db))
    store = Store(db, config["security"])
    owner = store.register("testowner", "test-password-123")
    business = store.create_business(owner, "Synthetic test business")
    at = AppTest.from_file(str(ROOT / "sme_ai_dashboard.py"), default_timeout=45)
    at.session_state["user"] = {"id": owner, "username": "testowner"}
    at.session_state["active_business"] = business
    at.session_state["business_choice"] = business
    at.session_state["financials"] = financials
    at.session_state["nav"] = "Overview"
    at.session_state["opening_confirmed"] = True
    at.session_state["opening_cash"] = 10000.0
    at.session_state["models"] = ["Last value", "Linear trend"]
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at, store, owner, business


def test_signup_login_and_empty_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("UDYOG_DB_PATH", str(tmp_path / "auth.sqlite"))
    at = AppTest.from_file(str(ROOT / "sme_ai_dashboard.py"), default_timeout=30).run()
    assert not at.exception
    at.text_input(key="register_username").set_value("newowner")
    at.text_input(key="register_password").set_value("safe-test-password-123")
    at.text_input(key="register_repeat").set_value("safe-test-password-123")
    click_label(at, "Create account")
    at.text_input(key="login_username").set_value("newowner")
    at.text_input(key="login_password").set_value("safe-test-password-123")
    click_label(at, "Sign in")
    assert at.session_state["user"]["username"] == "newowner"
    next(x for x in at.text_input if x.label == "Business name").set_value("My Shop")
    click_label(at, "Create workspace")
    at.radio(key="nav").set_value("Overview").run()
    assert not at.exception and any("Upload and validate" in x.value for x in at.info)


def test_all_pages_and_scenario_loan_persistence(tmp_path, monkeypatch, config, financials):
    at, store, owner, business = app_ready(tmp_path, monkeypatch, config, financials)
    for page in ["Forecasts", "Cash & scenarios", "Transactions", "Loan", "Ask data", "Invoices", "Reports & history", "Data"]:
        at.radio(key="nav").set_value(page).run()
        assert not at.exception, (page, [e.message for e in at.exception])
    at.radio(key="nav").set_value("Cash & scenarios").run()
    at.number_input(key="scenario_receipts_pct").set_value(-15.0)
    click_label(at, "Apply scenario")
    at.radio(key="nav").set_value("Loan").run()
    at.number_input(key="loan_principal").set_value(120000.0)
    at.number_input(key="loan_annual_rate").set_value(12.0)
    at.number_input(key="loan_upfront_spend").set_value(120000.0)
    click_label(at, "Apply loan assumptions")
    at.radio(key="nav").set_value("Overview").run()
    at.radio(key="nav").set_value("Forecasts").run()
    at.radio(key="nav").set_value("Cash & scenarios").run()
    assert at.number_input(key="scenario_receipts_pct").value == -15.0
    at.radio(key="nav").set_value("Loan").run()
    assert at.number_input(key="loan_principal").value == 120000.0
    at.radio(key="nav").set_value("Reports & history").run()
    click_label(at, "Save current analysis")
    runs = store.runs(owner, business)
    assert len(runs) == 1
    saved = store.load_run(owner, business, runs[0]["id"])
    assert saved["settings"]["scenario"]["receipts_pct"] == -15
    assert saved["settings"]["loan"]["principal"] == 120000
    click_label(at, "Generate current PDF")
    assert at.session_state["report"]["bytes"].startswith(b"%PDF")
    old_hash = at.session_state["report"]["digest"]
    at.number_input(key="buffer").set_value(50000.0).run()
    assert at.session_state["report"]["digest"] == old_hash
    assert any("Inputs changed" in x.value for x in at.info)
    click_label(at, "Restore saved inputs")
    assert at.radio(key="nav").value == "Overview"
    assert at.session_state["scenario_config"]["receipts_pct"] == -15
    assert at.number_input(key="buffer").value == 0.0


def test_assistant_uses_new_data_and_no_transactions(tmp_path, monkeypatch, config, financials):
    at, *_ = app_ready(tmp_path, monkeypatch, config, financials)
    at.radio(key="nav").set_value("Ask data").run()
    next(x for x in at.text_input if x.label == "Your question").set_value("What is my total revenue?")
    click_label(at, "Ask")
    answer = at.session_state["answer"]["text"]
    assert f"{financials.revenue.sum():,.2f}" in answer
    next(x for x in at.text_input if x.label == "Your question").set_value("Any fraud flags?")
    click_label(at, "Ask")
    assert "No transaction file" in at.session_state["answer"]["text"]


def test_switching_business_clears_financial_data(tmp_path, monkeypatch, config, financials):
    at, store, owner, first = app_ready(tmp_path, monkeypatch, config, financials)
    second = store.create_business(owner, "Second business")
    at.run()
    at.selectbox(key="business_choice").set_value(second).run()
    assert "financials" not in at.session_state
    assert not at.exception
