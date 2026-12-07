"""Streamlit interface. All business results come from supplied records and inputs."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import __version__
from .anomalies import reviewed_metrics, screen_transactions
from .assistant import evidence, local_answer, ollama_answer
from .config import load_config, database_path
from .data import (read_table, validate_financials, validate_transactions, frame_records,
                   from_records, fingerprint, safe_csv, money)
from .finance import kpis, emi, amortization, cash_projection, cash_summary, recommendations
from .forecasting import forecast_series, balance_error_bands, metrics
from .ocr import extract_text, invoice_candidates
from .reporting import build_report
from .storage import Store


NAV = ["Data", "Overview", "Forecasts", "Cash & scenarios", "Transactions", "Loan",
       "Ask data", "Invoices", "Reports & history"]


def money_text(value, currency):
    return "Unavailable" if value is None or pd.isna(value) else f"{currency} {value:,.2f}"


def auth_ui(store):
    if "user" in st.session_state:
        return st.session_state.user
    st.title("Udyog Mitra")
    st.write("Forecast your business. Explore cash decisions. Keep the evidence.")
    login, signup = st.tabs(["Sign in", "Create account"])
    with login, st.form("login"):
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")
        if st.form_submit_button("Sign in", type="primary"):
            user, error = store.login(username, password)
            if error:
                st.error(error)
            else:
                st.session_state.clear()
                st.session_state.user = user
                st.rerun()
    with signup, st.form("signup"):
        username = st.text_input("Choose a username", key="register_username")
        password = st.text_input("Choose a password", type="password", key="register_password")
        repeated = st.text_input("Repeat password", type="password", key="register_repeat")
        st.caption("Accounts and saved analyses are stored on the computer running this app.")
        if st.form_submit_button("Create account"):
            try:
                if password != repeated:
                    raise ValueError("Passwords do not match.")
                store.register(username, password)
                st.success("Account created. Sign in using the first tab.")
            except ValueError as exc:
                st.error(str(exc))
    st.stop()


def workspace_ui(store, user):
    st.sidebar.title("Udyog Mitra")
    st.sidebar.caption(f"Signed in as {user['username']}")
    if st.sidebar.button("Sign out"):
        st.session_state.clear()
        st.rerun()
    businesses = store.businesses(user["id"])
    with st.sidebar.expander("Create business workspace", expanded=not businesses):
        with st.form("new_business"):
            name = st.text_input("Business name")
            if st.form_submit_button("Create workspace"):
                try:
                    store.create_business(user["id"], name)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    if not businesses:
        st.info("Create your business workspace in the sidebar to begin.")
        st.stop()
    names = {row["id"]: row["name"] for row in businesses}
    selected = st.sidebar.selectbox("Business", list(names), format_func=names.get, key="business_choice")
    if st.session_state.get("active_business") != selected:
        for key in list(st.session_state):
            if key not in {"user", "business_choice"}:
                del st.session_state[key]
        st.session_state.active_business = selected
    return selected, names[selected]


def restore_pending():
    payload = st.session_state.pop("pending_restore", None)
    if payload is None:
        return
    for key in list(st.session_state):
        if key not in {"user", "business_choice", "active_business"}:
            del st.session_state[key]
    st.session_state.financials = from_records(payload["financials"])
    st.session_state.transactions = from_records(payload.get("transactions", []))
    st.session_state.adjustments = from_records(payload.get("adjustments", []))
    st.session_state.quality_notes = payload.get("quality_notes", [])
    st.session_state.source_metadata = payload.get("source_metadata", {})
    st.session_state.restored_settings = payload["settings"]
    st.session_state.nav = "Overview"
    st.session_state.restore_notice = "Saved inputs restored. Results are recalculated with the installed model versions."


def setting_value(section, key, default):
    return st.session_state.get("restored_settings", {}).get(section, {}).get(key, default)


def settings_ui(config):
    f = config["forecast"]
    with st.sidebar.expander("Forecast settings"):
        horizon = st.number_input("Months ahead", 1, 24, int(setting_value("forecast", "horizon", f["horizon"])), key="horizon")
        minimum = st.number_input("Minimum training months", 3, 120, int(setting_value("forecast", "min_train", f["min_train"])), key="min_train")
        holdout = st.number_input("Untouched holdout months", 1, 24, int(setting_value("forecast", "holdout", f["holdout"])), key="holdout")
        season = st.number_input("Season length (months)", 2, 24, int(setting_value("forecast", "seasonal_period", f["seasonal_period"])), key="season")
        origins = st.number_input("Maximum validation origins", 3, 60, int(setting_value("forecast", "max_origins", f["max_origins"])), key="max_origins")
        min_origins = st.number_input("Minimum validation origins", 2, int(origins), min(int(origins), int(setting_value("forecast", "min_origins", f["min_origins"]))), key="min_origins")
        coverage = st.slider("Empirical band target coverage", 0.50, 0.99, float(setting_value("forecast", "interval_coverage", f["interval_coverage"])), 0.01, key="coverage")
        min_samples = st.number_input("Minimum errors per band", 3, 60, int(setting_value("forecast", "min_interval_samples", f["min_interval_samples"])), key="min_samples")
        models = st.multiselect("Candidate models", f["models"], default=setting_value("forecast", "models", f["models"]), key="models")
        st.caption("Model selection uses rolling validation. Holdout results are reported separately.")
    with st.sidebar.expander("Transaction settings"):
        a = config["anomaly"]
        fraction = st.slider("Fraction to prioritise for model review", 0.01, 0.30, float(setting_value("anomaly", "review_fraction", a["review_fraction"])), 0.01, key="review_fraction")
        min_rows = st.number_input("Minimum transactions for model", 10, 10000, int(setting_value("anomaly", "minimum_rows", a["minimum_rows"])), key="minimum_rows")
        trees = st.number_input("Isolation Forest trees", 50, 1000, int(setting_value("anomaly", "trees", a["trees"])), step=50, key="trees")
        seed = st.number_input("Reproducibility seed", 0, 1000000, int(setting_value("anomaly", "random_seed", a["random_seed"])), key="seed")
    with st.sidebar.expander("Cash and currency"):
        currency = st.text_input("Currency label (no conversion)", setting_value("cash", "currency", config["app"]["currency"]), key="currency").strip() or config["app"]["currency"]
        opening = st.number_input("Cash immediately before first uploaded month", value=float(setting_value("cash", "opening_cash", 0.0)), step=1000.0, key="opening_cash")
        confirmed = st.checkbox("I have entered the actual opening cash balance", value=bool(setting_value("cash", "opening_confirmed", False)), key="opening_confirmed")
        buffer = st.number_input("Minimum cash buffer", min_value=0.0, value=float(setting_value("cash", "buffer", 0.0)), step=1000.0, key="buffer")
    return {"forecast": {"horizon": horizon, "min_train": minimum, "holdout": holdout,
        "seasonal_period": season, "max_origins": origins, "min_origins": min_origins,
        "interval_coverage": coverage, "min_interval_samples": min_samples, "models": models},
        "anomaly": {"review_fraction": fraction, "minimum_rows": min_rows, "trees": trees, "random_seed": seed},
        "cash": {"currency": currency, "opening_cash": opening, "opening_confirmed": confirmed, "buffer": buffer}}


def upload_table(label, key, config):
    upload = st.file_uploader(label, ["csv", "xlsx", "xls"], key=key)
    if upload is None:
        return None, None
    try:
        content = upload.getvalue()
        sheet = 0
        if upload.name.lower().endswith((".xlsx", ".xls")):
            if len(content) > config["app"]["max_upload_mb"] * 1024 ** 2:
                raise ValueError("Upload exceeds configured file-size limit.")
            with pd.ExcelFile(io.BytesIO(content)) as workbook:
                sheet = st.selectbox("Worksheet", workbook.sheet_names, key=key + "_sheet")
        frame = read_table(content, upload.name, config["app"]["max_upload_mb"] * 1024 ** 2,
                           config["app"]["max_rows"], sheet)
        st.dataframe(frame.head(10), width="stretch", hide_index=True)
        return frame, {"filename": upload.name, "sha256": hashlib.sha256(content).hexdigest(), "sheet": sheet}
    except Exception as exc:
        st.error(f"Could not read file: {exc}")
        return None, None


def column_mapping(raw, fields, key, required=()):
    columns = list(raw.columns)
    mapping = {}
    slots = st.columns(min(3, len(fields)))
    hints = {"date": ("date", "month", "period"), "revenue": ("revenue", "sales", "income"),
        "expenses": ("expenses", "expense", "cost"), "amount": ("amount", "value"),
        "cash_received": ("cash_received", "receipts", "cash in"), "cash_paid": ("cash_paid", "payments", "cash out")}
    for i, field in enumerate(fields):
        suggested = next((c for c in columns if any(h in c.lower() for h in hints.get(field, (field,)))), None)
        options = [None] + columns
        with slots[i % len(slots)]:
            selected = st.selectbox(field.replace("_", " ").title() + (" *" if field in required else ""), options,
                index=options.index(suggested), format_func=lambda v: "Not mapped" if v is None else v, key=f"{key}_{field}")
            mapping[field] = selected
    return mapping


def show_validation(result):
    for message in result.errors:
        st.error(message)
    for message in result.warnings:
        st.warning(message)


def data_page(config):
    st.title("Your business data")
    st.write("Upload monthly records, confirm their meaning, and review validation before analysis.")
    with st.expander("Blank upload templates"):
        st.caption("Templates contain headers only. Your own column names are supported through mapping.")
        st.download_button("Monthly financials template", b"date,revenue,expenses,cash_received,cash_paid\n", "monthly_financials_template.csv", "text/csv")
        st.download_button("Transactions template", b"date,amount,description,vendor,category,transaction_id\n", "transactions_template.csv", "text/csv")
    raw, metadata = upload_table("Monthly financials", "financial_upload", config)
    if raw is not None:
        key = "fin_" + metadata["sha256"][:12]
        mapping = column_mapping(raw, ["date", "revenue", "expenses", "cash_received", "cash_paid"], key,
                                 required=("date", "revenue", "expenses"))
        extras = st.multiselect("Additional expense-category columns (optional)", [c for c in raw if c not in mapping.values()], key=key + "extras")
        a, b, c = st.columns(3)
        duplicate_policy = a.selectbox("Multiple rows in one month", ["Reject", "Sum additive rows"], key=key + "duplicates")
        missing_policy = b.selectbox("Missing months", ["Reject", "Confirm zero activity"], key=key + "missing")
        invalid_policy = c.selectbox("Invalid rows", ["Reject", "Exclude invalid rows"], key=key + "invalid")
        dayfirst = st.checkbox("Dates use day/month/year when ambiguous", True, key=key + "dayfirst")
        negatives = st.checkbox("Allow negative values (e.g. net refunds); forecasts may also be negative", False, key=key + "negative")
        cash_basis = st.checkbox("My revenue and expense columns are actual cash received and paid", False, key=key + "cashbasis")
        st.caption("Use one complete month per row. Include years in dates. Numbers must use a dot decimal separator. Summing is suitable only for additive flow records.")
        if st.button("Validate and use financials", type="primary"):
            result = validate_financials(raw, mapping, duplicate_policy=duplicate_policy, missing_policy=missing_policy,
                invalid_policy=invalid_policy, dayfirst=dayfirst, allow_negative=negatives, cash_basis=cash_basis, extra_columns=extras)
            show_validation(result)
            if result.ok:
                st.session_state.financials = result.data
                st.session_state.quality_notes = result.warnings
                st.session_state.allow_negative = negatives
                st.session_state.source_metadata = {"financials": {**metadata, "mapping": mapping,
                    "duplicate_policy": duplicate_policy, "missing_policy": missing_policy,
                    "invalid_policy": invalid_policy, "dayfirst": dayfirst, "allow_negative": negatives,
                    "cash_basis": cash_basis, "extra_columns": extras},
                    "transactions": st.session_state.get("source_metadata", {}).get("transactions")}
                st.success(f"Validated {len(result.data)} months. Open Overview or Forecasts in the sidebar.")
    st.divider()
    raw_txn, metadata_txn = upload_table("Transactions (optional)", "transactions_upload", config)
    if raw_txn is not None:
        key = "txn_" + metadata_txn["sha256"][:12]
        mapping = column_mapping(raw_txn, ["date", "amount", "description", "vendor", "category", "transaction_id"], key, required=("amount",))
        dayfirst = st.checkbox("Transaction dates use day/month/year", True, key=key + "dayfirst")
        policy = st.selectbox("Invalid transaction rows", ["Reject", "Exclude invalid rows"], key=key + "invalid")
        if st.button("Validate and use transactions"):
            result = validate_transactions(raw_txn, mapping, dayfirst=dayfirst, invalid_policy=policy)
            show_validation(result)
            if result.ok:
                st.session_state.transactions = result.data
                metadata_all = st.session_state.get("source_metadata", {})
                metadata_all["transactions"] = {**metadata_txn, "mapping": mapping, "dayfirst": dayfirst, "invalid_policy": policy, "quality_notes": result.warnings}
                st.session_state.source_metadata = metadata_all
                st.success(f"Validated {len(result.data)} transactions.")
    if not st.session_state.get("transactions", pd.DataFrame()).empty and st.button("Remove current transaction data"):
        st.session_state.transactions = pd.DataFrame()
        st.rerun()
    if "financials" in st.session_state:
        st.subheader("Current validated financials")
        st.dataframe(st.session_state.financials, width="stretch", hide_index=True)
        st.download_button("Download cleaned data", safe_csv(st.session_state.financials), "cleaned_financials.csv", "text/csv")


@st.cache_data(show_spinner=False, max_entries=24)
def compute_forecasts(records, settings, nonnegative):
    frame = from_records(records)
    targets = [c for c in ("revenue", "expenses", "cash_received", "cash_paid") if c in frame]
    return {target: forecast_series(frame.date, frame[target], settings, nonnegative) for target in targets}


@st.cache_data(show_spinner=False, max_entries=24)
def compute_anomalies(records, settings):
    return screen_transactions(from_records(records), settings)


def chart_forecast(frame, target, result, currency):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=frame.date, y=frame[target], name="Actual", mode="lines+markers", line_color="#2563eb"))
    future = result.forecast
    fig.add_trace(go.Scatter(x=[frame.date.iloc[-1], *future.date], y=[frame[target].iloc[-1], *future.prediction],
                            name="Forecast", mode="lines+markers", line={"color": "#16a34a", "dash": "dash"}))
    fig.add_trace(go.Scatter(x=future.date, y=future.upper, mode="lines", line_width=0, showlegend=False, connectgaps=False))
    fig.add_trace(go.Scatter(x=future.date, y=future.lower, mode="lines", line_width=0, fill="tonexty",
                            fillcolor="rgba(22,163,74,.13)", name="Empirical error band", connectgaps=False))
    fig.update_layout(height=400, template="plotly_white", margin=dict(l=10, r=10, t=20, b=10),
                      yaxis_title=currency, legend=dict(orientation="h"))
    return fig


def overview_page(frame, forecasts, alerts, currency, baseline, buffer):
    st.title("Business overview")
    st.caption(f"Actual records: {frame.date.min():%b %Y} to {frame.date.max():%b %Y}. All figures use the selected currency label.")
    summary = kpis(frame)
    cards = st.columns(4)
    for col, metric in zip(cards[:3], ["Total revenue", "Total expenses", "Estimated profit"]):
        col.metric(metric, money_text(summary[metric], currency))
    cards[3].metric("Period margin", "Undefined" if summary["Period margin (%)"] is None else f"{summary['Period margin (%)']:.1f}%")
    st.plotly_chart(chart_forecast(frame, "revenue", forecasts["revenue"], currency), width="stretch")
    st.subheader("Evidence and suggested actions")
    st.dataframe(alerts, width="stretch", hide_index=True)
    if baseline is not None:
        summary = cash_summary(baseline, buffer)
        a, b, c = st.columns(3)
        a.metric("Current cash from uploaded ledger", money_text(summary["Current cash"], currency))
        b.metric("Lowest forecast cash", money_text(summary["Lowest projected cash"], currency))
        c.metric("First month below buffer", summary["First month below buffer"] or "None in horizon")


def forecast_page(frame, forecasts, currency):
    st.title("Forecasts and measured performance")
    target = st.selectbox("Series", list(forecasts), format_func=lambda s: s.replace("_", " ").title())
    result = forecasts[target]
    st.subheader(result.model)
    st.plotly_chart(chart_forecast(frame, target, result, currency), width="stretch")
    st.dataframe(result.forecast, width="stretch", hide_index=True)
    st.download_button("Download forecast", safe_csv(result.forecast), f"{target}_forecast.csv", "text/csv")
    st.subheader("Candidate comparison: rolling validation")
    st.dataframe(result.comparison, width="stretch", hide_index=True)
    for note in result.notes:
        st.caption(note)
    if not result.holdout.empty:
        st.subheader("Untouched holdout")
        measured = metrics(result.holdout.actual, result.holdout.prediction)
        a, b, c = st.columns(3)
        a.metric("MAE", money_text(measured["MAE"], currency))
        b.metric("RMSE", money_text(measured["RMSE"], currency))
        covered = result.holdout.covered.dropna()
        c.metric("Observed interval coverage", f"{covered.astype(float).mean():.0%} ({len(covered)} points)" if len(covered) else "Unavailable")
        st.dataframe(result.holdout, width="stretch", hide_index=True)
        st.subheader("Validation error by forecast horizon")
        grouped = result.validation.groupby("step").error.agg(MAE=lambda e: e.abs().mean(), RMSE=lambda e: np.sqrt(np.mean(e ** 2)), Samples="count").reset_index()
        st.dataframe(grouped, width="stretch", hide_index=True)


def scenario_settings():
    defaults = st.session_state.get("restored_settings", {}).get("scenario", {})
    retained = st.session_state.setdefault("scenario_config", {"receipts_pct": 0.0,
        "payments_pct": 0.0, "extra_monthly_cost": 0.0, "delay_months": 0, **defaults})
    return dict(retained)


def loan_settings():
    defaults = st.session_state.get("restored_settings", {}).get("loan", {})
    values = {"principal": 0.0, "annual_rate": 0.0, "months": 12, "existing_emi": 0.0, "existing_in_paid": True, "upfront_spend": 0.0}
    retained = st.session_state.setdefault("loan_config", {**values, **defaults})
    return dict(retained)


def cash_chart(baseline, scenario, loan, buffer, currency):
    fig = go.Figure()
    for label, projection, colour in [("Baseline", baseline, "#2563eb"), ("Scenario", scenario, "#db2777"), ("Scenario + loan", loan, "#16a34a")]:
        if projection is not None:
            fig.add_trace(go.Scatter(x=projection.date, y=projection.closing_cash, name=label, mode="lines+markers", line_color=colour))
    fig.add_hline(y=buffer, line_dash="dot", annotation_text="Your minimum buffer")
    if baseline.lower.notna().any():
        fig.add_trace(go.Scatter(x=baseline.date, y=baseline.upper, line_width=0, showlegend=False, connectgaps=False))
        fig.add_trace(go.Scatter(x=baseline.date, y=baseline.lower, line_width=0, fill="tonexty", name="Baseline empirical band", fillcolor="rgba(37,99,235,.10)", connectgaps=False))
    fig.update_layout(height=390, template="plotly_white", yaxis_title=currency, legend=dict(orientation="h"), margin=dict(t=25, b=20))
    return fig


def cash_page(frame, forecasts, settings, baseline, scenario, loan):
    st.title("Cash and scenario planning")
    if baseline is None:
        st.info("Map cash received and cash paid (or confirm cash-basis accounting), then confirm the actual opening cash balance in the sidebar.")
        return
    st.caption("Opening cash is measured immediately before the first historical month. Historical cash receipts minus payments determine the current balance.")
    with st.form("scenario_form"):
        a, b = st.columns(2)
        current = settings["scenario"]
        receipts_pct = a.number_input("Change forecast receipts (%)", min_value=-100.0, max_value=1000.0, value=float(current["receipts_pct"]), step=1.0, key="scenario_receipts_pct")
        payments_pct = b.number_input("Change forecast payments (%)", min_value=-100.0, max_value=1000.0, value=float(current["payments_pct"]), step=1.0, key="scenario_payments_pct")
        extra_cost = a.number_input("Additional monthly cash cost", min_value=0.0, value=float(current["extra_monthly_cost"]), step=1000.0, key="scenario_extra_monthly_cost")
        delay = b.number_input("Delay all forecast receipts (months)", min_value=0, max_value=24, value=int(current["delay_months"]), step=1, key="scenario_delay_months")
        st.caption("This is a user-defined cash scenario. A receipt delay shifts projected receipts later; amounts beyond the horizon remain uncollected within this view.")
        if st.form_submit_button("Apply scenario", type="primary"):
            st.session_state.scenario_config = {"receipts_pct": receipts_pct, "payments_pct": payments_pct,
                                                "extra_monthly_cost": extra_cost, "delay_months": delay}
            st.rerun()
    with st.expander("Additional dated receipts and payments"):
        st.write("Add only commitments excluded from the baseline forecasts, such as a one-off purchase. These amounts are added to both baseline and scenario. Do not enter an invoice already represented in the forecast.")
        existing = st.session_state.get("adjustments", pd.DataFrame(columns=["date", "extra_receipts", "extra_payments", "description"]))
        if existing.empty:
            existing = pd.DataFrame({"date": pd.Series(dtype="datetime64[ns]"), "extra_receipts": pd.Series(dtype=float), "extra_payments": pd.Series(dtype=float), "description": pd.Series(dtype=str)})
        edited = st.data_editor(existing, num_rows="dynamic", width="stretch", hide_index=True, key="adjustments_editor",
            column_config={"date": st.column_config.DateColumn("Due month/date", required=True),
                "extra_receipts": st.column_config.NumberColumn("Extra receipts", min_value=0, default=0),
                "extra_payments": st.column_config.NumberColumn("Extra payments", min_value=0, default=0)})
        if st.button("Apply commitments"):
            try:
                cleaned = edited.copy()
                if not cleaned.empty:
                    cleaned["date"] = pd.to_datetime(cleaned.date, errors="coerce").dt.to_period("M").dt.to_timestamp()
                    for col in ("extra_receipts", "extra_payments"):
                        cleaned[col] = cleaned[col].fillna(0).map(money)
                    if cleaned[["date", "extra_receipts", "extra_payments"]].isna().any().any() or (cleaned[["extra_receipts", "extra_payments"]] < 0).any().any():
                        raise ValueError("Enter valid dates and nonnegative amounts in every commitment row.")
                    allowed = forecasts["cash_received"].forecast.date
                    if not cleaned.date.isin(allowed).all():
                        raise ValueError("Every commitment must fall within the current forecast horizon.")
                st.session_state.adjustments = cleaned
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    currency, buffer = settings["cash"]["currency"], settings["cash"]["buffer"]
    st.plotly_chart(cash_chart(baseline, scenario, loan, buffer, currency), width="stretch")
    summaries = {"Baseline": cash_summary(baseline, buffer), "Scenario": cash_summary(scenario, buffer)}
    if loan is not None:
        summaries["Scenario + loan"] = cash_summary(loan, buffer)
    st.dataframe(pd.DataFrame(summaries).T, width="stretch")
    st.caption(f"Receipts shifted beyond the displayed horizon: {money_text(scenario.attrs.get('receipts_shifted_beyond_horizon', 0), currency)}.")
    st.dataframe(scenario, width="stretch", hide_index=True)
    st.download_button("Download scenario projection", safe_csv(scenario), "cash_scenario.csv", "text/csv")


def transactions_page(screened, note, store, user, business_id):
    st.title("Transaction review")
    st.caption(note)
    if screened.empty:
        st.info("Upload transactions in Data to enable screening. No simulated transactions are used.")
        return
    a, b, c = st.columns(3)
    a.metric("Transactions", len(screened))
    b.metric("Flagged for review", int(screened.flagged.sum()))
    c.metric("Possible duplicate rows", int(screened.possible_duplicate.sum()))
    saved = store.reviews(user["id"], business_id)
    display = screened.copy()
    display["decision"] = display.row_id.map(lambda x: saved.get(x, {}).get("decision", "Unreviewed"))
    display["notes"] = display.row_id.map(lambda x: saved.get(x, {}).get("notes", ""))
    only_flagged = st.checkbox("Show flagged rows only", True)
    shown = display.loc[display.flagged] if only_flagged else display
    edited = st.data_editor(shown, hide_index=True, width="stretch", key="transaction_reviews",
        disabled=list(screened.columns), column_config={"decision": st.column_config.SelectboxColumn("Review decision",
            options=["Unreviewed", "Valid", "Confirmed anomaly", "Needs investigation"], required=True)})
    if st.button("Save review decisions"):
        store.save_reviews(user["id"], business_id, edited[["row_id", "decision", "notes"]].to_dict("records"))
        st.success("Review decisions saved.")
        saved = store.reviews(user["id"], business_id)
    measured = reviewed_metrics(screened, {k: v["decision"] for k, v in saved.items()})
    if measured:
        st.write(measured)
        st.caption("Metrics cover the reviewed subset only. Reviewing just flagged rows biases evaluation; include unflagged rows for recall assessment.")
    display["decision"] = display.row_id.map(lambda x: saved.get(x, {}).get("decision", "Unreviewed"))
    display["notes"] = display.row_id.map(lambda x: saved.get(x, {}).get("notes", ""))
    st.download_button("Export screening results", safe_csv(display), "transaction_review.csv", "text/csv")


def loan_page(frame, baseline, scenario, loan, settings):
    st.title("Loan repayment and cash headroom")
    with st.form("loan_form"):
        a, b, c = st.columns(3)
        current = settings["loan"]
        principal = a.number_input("Requested principal", min_value=0.0, value=float(current["principal"]), step=10000.0, key="loan_principal")
        rate = b.number_input("Annual interest rate (%)", min_value=0.0, max_value=100.0, value=float(current["annual_rate"]), step=0.1, key="loan_annual_rate")
        months = c.number_input("Tenure (months)", min_value=1, max_value=600, value=int(current["months"]), step=1, key="loan_months")
        existing_emi = a.number_input("Existing monthly repayments", min_value=0.0, value=float(current["existing_emi"]), step=1000.0, key="loan_existing_emi")
        already = b.checkbox("Existing repayments are already in cash paid", value=bool(current["existing_in_paid"]), key="loan_existing_in_paid")
        spend = c.number_input("Upfront use of new loan proceeds", min_value=0.0, value=float(current["upfront_spend"]), step=10000.0, key="loan_upfront_spend")
        st.caption("Fixed-rate, reducing-balance EMI; fees and insurance excluded. New loan proceeds, upfront spending and the first EMI occur in the first forecast month. Existing repayments not already in cash paid are deducted separately.")
        if st.form_submit_button("Apply loan assumptions", type="primary"):
            st.session_state.loan_config = {"principal": principal, "annual_rate": rate, "months": months,
                "existing_emi": existing_emi, "existing_in_paid": already, "upfront_spend": spend}
            st.rerun()
    selected = settings["loan"]
    if selected["principal"] <= 0:
        st.info("Enter a principal amount and your actual loan terms to calculate repayments.")
        return
    schedule = amortization(selected["principal"], selected["annual_rate"], selected["months"], frame.date.iloc[-1] + pd.offsets.MonthBegin())
    currency = settings["cash"]["currency"]
    a, b, c = st.columns(3)
    a.metric("Monthly EMI", money_text(emi(selected["principal"], selected["annual_rate"], selected["months"]), currency))
    b.metric("Total interest", money_text(schedule.interest.sum(), currency))
    c.metric("Total repaid", money_text(schedule.payment.sum(), currency))
    if loan is not None:
        summary = cash_summary(loan, settings["cash"]["buffer"])
        st.metric("Lowest cash after scenario and loan", money_text(summary["Lowest projected cash"], currency))
        if summary["First month below buffer"]:
            st.warning(f"Projected cash falls below your buffer in {summary['First month below buffer']} under these assumptions.")
        else:
            st.success("Projected cash stays above your selected buffer within the displayed forecast horizon.")
        st.caption("This result covers the forecast horizon, which may be shorter than the loan tenure. It is not a lender eligibility or approval assessment.")
        st.plotly_chart(cash_chart(baseline, scenario, loan, settings["cash"]["buffer"], currency), width="stretch")
    else:
        st.info("Repayment calculations are available. Cash headroom also requires actual cash records and a confirmed opening balance.")
    st.dataframe(schedule, width="stretch", hide_index=True)
    st.download_button("Download repayment schedule", safe_csv(schedule), "loan_amortization.csv", "text/csv")


def assistant_page(frame, forecasts, baseline, screened, settings, digest):
    st.title("Ask your business data")
    st.caption("Examples: Why did profit change? What was revenue in 2026-06? When will cash fall below my buffer? What is my EMI?")
    mode = st.radio("Answer engine", ["Offline data answers", "Local Ollama model"], horizontal=True)
    if mode == "Local Ollama model":
        st.info("Configure OLLAMA_MODEL in .env. Clicking Ask sends the current analysis to Ollama on this computer. No hosted AI service is required.")
    question = st.text_input("Your question")
    loan_summary = None
    if settings["loan"]["principal"] > 0:
        values = settings["loan"]
        monthly = emi(values["principal"], values["annual_rate"], values["months"])
        loan_summary = {"emi": monthly, "total_interest": monthly * values["months"] - values["principal"]}
    context = evidence(frame, forecasts, baseline, screened, settings["cash"]["buffer"], loan_summary)
    if st.button("Ask", type="primary") and question.strip():
        try:
            with st.spinner("Reading the current analysis..."):
                answer = (local_answer(question, frame, forecasts, baseline, screened, settings["cash"]["buffer"],
                    settings["cash"]["currency"], loan_summary) if mode == "Offline data answers" else ollama_answer(question, context))
            st.session_state.answer = {"digest": digest, "text": answer, "mode": mode}
        except ValueError as exc:
            st.error(str(exc))
    saved = st.session_state.get("answer")
    if saved and saved["digest"] == digest:
        st.write(saved["text"])
        if saved["mode"] == "Local Ollama model":
            st.caption("Model-generated explanation. Verify its numerical claims against the evidence below.")
    with st.expander("Evidence used by the assistant"):
        st.json(context)


def invoice_page(config):
    st.title("Invoice extraction")
    st.write("Extract a PDF or image locally, then verify its text and fields before exporting or adding a commitment.")
    upload = st.file_uploader("Invoice PDF or image", ["pdf", "png", "jpg", "jpeg", "tif", "tiff"], key="invoice_upload")
    language = st.text_input("Tesseract language code", config["ocr"]["language"], help="Install language packs before selecting them; e.g. eng, hin, mar.")
    digest = hashlib.sha256(upload.getvalue()).hexdigest() if upload is not None else None
    if upload is not None and st.button("Extract invoice", type="primary"):
        try:
            if len(upload.getvalue()) > config["app"]["max_upload_mb"] * 1024 ** 2:
                raise ValueError("Invoice exceeds the configured upload limit.")
            with st.spinner("Extracting locally..."):
                text, notes = extract_text(upload.getvalue(), upload.name, {**config["ocr"], "language": language})
            st.session_state.ocr_result = {"digest": digest, "text": text, "notes": notes}
        except Exception as exc:
            st.error(f"Extraction unavailable: {exc}. See optional OCR setup in README.")
    result = st.session_state.get("ocr_result")
    if not result or result["digest"] != digest:
        return
    for note in result["notes"]:
        st.caption(note)
    text = st.text_area("Review extracted text", result["text"], height=220, key="ocr_text_" + digest[:10])
    proposed = invoice_candidates(text)
    reviewed = st.data_editor(pd.DataFrame([proposed]), width="stretch", hide_index=True, key="ocr_fields_" + hashlib.sha256(text.encode()).hexdigest()[:10])
    direction = st.selectbox("Commitment direction", ["Payment", "Receipt"])
    confirmed = st.checkbox("I checked the date and amount against the original document")
    st.download_button("Export reviewed invoice fields", safe_csv(reviewed), "reviewed_invoice.csv", "text/csv", disabled=not confirmed)
    incremental = st.checkbox("This commitment is additional to amounts already represented in the cash forecast")
    if st.button("Add to cash commitments", disabled=not (confirmed and incremental)):
        row = reviewed.iloc[0]
        date = pd.to_datetime(row.due_date, errors="coerce")
        amount = money(row.amount)
        if pd.isna(date) or pd.isna(amount) or amount < 0:
            st.error("Enter a valid due date and nonnegative amount first.")
        else:
            existing = st.session_state.get("adjustments", pd.DataFrame())
            description = f"{row.invoice_id} {row.description}".strip()
            added = pd.DataFrame([{"date": date.to_period("M").to_timestamp(), "extra_receipts": amount if direction == "Receipt" else 0.0,
                                  "extra_payments": amount if direction == "Payment" else 0.0, "description": description}])
            if not existing.empty and ((existing.date == added.date.iloc[0]) & (existing.description == description) &
                                      (existing.extra_receipts == added.extra_receipts.iloc[0]) & (existing.extra_payments == added.extra_payments.iloc[0])).any():
                st.error("An identical commitment already exists.")
            else:
                st.session_state.adjustments = pd.concat([existing, added], ignore_index=True)
                st.success("Commitment added. Review its date and effect in Cash & scenarios.")


def history_page(store, user, business_id, business_name, payload, digest, summary, forecasts, alerts,
                 baseline, scenario, loan, quality_notes, anomaly_note):
    st.title("Reports and saved history")
    if payload is not None:
        label = st.text_input("Name this analysis", value=f"Analysis {datetime.now():%Y-%m-%d}")
        if st.button("Save current analysis", type="primary"):
            store.save_run(user["id"], business_id, label, digest, payload, summary)
            st.success("Inputs, settings and measured results saved to this business workspace.")
        if st.button("Generate current PDF"):
            with st.spinner("Building the report..."):
                data = build_report(business_name, digest, summary, payload["settings"], forecasts, alerts,
                                    baseline, scenario, loan, quality_notes, anomaly_note)
            st.session_state.report = {"digest": digest, "bytes": data}
        cached = st.session_state.get("report")
        if cached and cached["digest"] == digest:
            st.download_button("Download current PDF", cached["bytes"], f"udyog_report_{digest[:10]}.pdf", "application/pdf")
        elif cached:
            st.info("Inputs changed. Generate a new PDF to match the current analysis.")
        st.download_button("Export full analysis JSON", json.dumps(payload, indent=2, ensure_ascii=False).encode(),
                           f"analysis_{digest[:10]}.json", "application/json")
    runs = store.runs(user["id"], business_id)
    if not runs:
        st.info("Saved analyses will appear here.")
        return
    st.subheader("Saved analyses")
    display = pd.DataFrame([{**{k: r[k] for k in ("id", "label", "created_at")}, **json.loads(r["summary"])} for r in runs])
    st.dataframe(display, width="stretch", hide_index=True)
    names = {r["id"]: f"#{r['id']} - {r['label']} ({r['created_at']})" for r in runs}
    selected = st.selectbox("Analysis to restore", list(names), format_func=names.get)
    if st.button("Restore saved inputs"):
        st.session_state.pending_restore = store.load_run(user["id"], business_id, selected)
        st.rerun()
    comparisons = st.multiselect("Compare saved analyses", list(names), format_func=names.get)
    if comparisons:
        st.dataframe(display.loc[display.id.isin(comparisons)].set_index("id").T, width="stretch")


def serialise_results(forecasts):
    return {name: {"model": r.model, "forecast": frame_records(r.forecast), "comparison": frame_records(r.comparison),
                   "holdout": frame_records(r.holdout), "validation": frame_records(r.validation), "notes": r.notes}
            for name, r in forecasts.items()}


def runtime_versions():
    import platform
    from importlib.metadata import version
    return {"python": platform.python_version(), **{name: version(name) for name in
        ("streamlit", "pandas", "numpy", "statsmodels", "scikit-learn", "plotly")}}


def main():
    config = load_config()
    st.set_page_config(page_title=config["app"]["title"], page_icon="📊", layout="wide")
    st.markdown("<style>.block-container{max-width:1450px;padding-top:2rem}div[data-testid='stMetric']{border:1px solid #dbeafe;border-radius:12px;padding:14px}h1{letter-spacing:-.03em}</style>", unsafe_allow_html=True)
    store = Store(database_path(), config["security"])
    user = auth_ui(store)
    business_id, business_name = workspace_ui(store, user)
    restore_pending()
    page = st.sidebar.radio("Workspace", NAV, key="nav")
    settings = settings_ui(config)
    settings["scenario"] = scenario_settings()
    settings["loan"] = loan_settings()
    st.sidebar.caption(f"Prototype v{__version__} · local storage")
    if "restore_notice" in st.session_state:
        st.success(st.session_state.pop("restore_notice"))
    if page == "Data":
        data_page(config)
        return
    if page == "Invoices":
        invoice_page(config)
        return
    frame = st.session_state.get("financials", pd.DataFrame())
    if frame.empty:
        if page == "Reports & history":
            history_page(store, user, business_id, business_name, None, None, {}, {}, pd.DataFrame(), None, None, None, [], "")
        else:
            st.info("Upload and validate your monthly financials in Data, or restore a saved analysis from Reports & history.")
        return
    if not settings["forecast"]["models"]:
        st.warning("Select at least one candidate model in Forecast settings.")
        return
    raw_transactions = st.session_state.get("transactions", pd.DataFrame())
    nonnegative = not st.session_state.get("source_metadata", {}).get("financials", {}).get("allow_negative", False)
    with st.spinner("Computing from your validated records..."):
        try:
            forecasts = compute_forecasts(frame_records(frame), settings["forecast"], nonnegative)
            screened, anomaly_note = compute_anomalies(frame_records(raw_transactions), settings["anomaly"])
        except ValueError as exc:
            st.error(str(exc))
            return
    baseline = scenario = loan = None
    adjustments = st.session_state.get("adjustments", pd.DataFrame())
    quality = list(st.session_state.get("quality_notes", []))
    cash_ready = {"cash_received", "cash_paid"}.issubset(frame.columns) and settings["cash"]["opening_confirmed"]
    if cash_ready:
        valid_dates = forecasts["cash_received"].forecast.date
        if not adjustments.empty:
            outside = ~adjustments.date.isin(valid_dates)
            if outside.any():
                st.warning(f"{outside.sum()} saved commitments fall outside this forecast horizon and are excluded from the displayed projection.")
                quality.append(f"{outside.sum()} additional commitments outside the forecast horizon are excluded from the displayed projection.")
        widths = balance_error_bands(forecasts["cash_received"], forecasts["cash_paid"] , settings["forecast"])
        args = (frame, forecasts["cash_received"], forecasts["cash_paid"], settings["cash"]["opening_cash"], settings)
        existing_loan = {"existing_emi": settings["loan"]["existing_emi"], "existing_in_paid": settings["loan"]["existing_in_paid"]}
        baseline = cash_projection(*args, adjustments=adjustments, loan=existing_loan, widths=widths)
        scenario = cash_projection(*args, adjustments=adjustments, scenario=settings["scenario"], loan=existing_loan)
        if settings["loan"]["principal"] > 0:
            loan = cash_projection(*args, adjustments=adjustments, scenario=settings["scenario"], loan=settings["loan"])
    alerts = recommendations(frame, forecasts, baseline, settings["cash"]["buffer"], screened)
    inputs = {"app_version": __version__, "financials": frame_records(frame), "transactions": frame_records(raw_transactions),
              "adjustments": frame_records(adjustments), "settings": settings, "quality_notes": quality,
              "source_metadata": st.session_state.get("source_metadata", {}), "runtime_versions": runtime_versions()}
    digest = fingerprint(inputs)
    payload = {**inputs, "analysis_hash": digest, "saved_at": datetime.now(timezone.utc).isoformat(),
               "results": serialise_results(forecasts), "alerts": frame_records(alerts),
               "cash_baseline": frame_records(baseline), "cash_scenario": frame_records(scenario), "cash_with_loan": frame_records(loan),
               "anomalies": frame_records(screened), "anomaly_note": anomaly_note,
               "reviews": store.reviews(user["id"], business_id)}
    summary = kpis(frame)
    if baseline is not None:
        summary.update(cash_summary(baseline, settings["cash"]["buffer"]))
    summary["Currency"] = settings["cash"]["currency"]
    currency = settings["cash"]["currency"]
    if page == "Overview":
        overview_page(frame, forecasts, alerts, currency, baseline, settings["cash"]["buffer"])
    elif page == "Forecasts":
        forecast_page(frame, forecasts, currency)
    elif page == "Cash & scenarios":
        cash_page(frame, forecasts, settings, baseline, scenario, loan)
    elif page == "Transactions":
        transactions_page(screened, anomaly_note, store, user, business_id)
    elif page == "Loan":
        loan_page(frame, baseline, scenario, loan, settings)
    elif page == "Ask data":
        assistant_page(frame, forecasts, baseline, screened, settings, digest)
    elif page == "Reports & history":
        history_page(store, user, business_id, business_name, payload, digest, summary, forecasts, alerts,
                     baseline, scenario, loan, quality, anomaly_note)
