"""Stateless analysis pipeline used by the web API.

Reuses the existing modules (data, forecasting, finance) unchanged. Every call receives the
uploaded file plus the user's explicit choices and returns JSON-safe results; nothing is stored.
"""
import base64
import binascii
import json

import numpy as np
import pandas as pd

from .advice import health_score, loan_readiness
from .data import fingerprint, frame_records, read_table, validate_financials
from .finance import amortization, cash_projection, cash_summary, emi, kpis, recommendations
from .forecast_cache import cached_forecast
from .forecasting import balance_error_bands, metrics

FIELDS = ("date", "revenue", "expenses", "cash_received", "cash_paid")
GUESSES = {
    "date": ("date", "month", "period"),
    "revenue": ("revenue", "sales", "income", "turnover"),
    "expenses": ("expense", "cost", "spend"),
    "cash_received": ("cash_received", "cash received", "receipts", "received", "inflow"),
    "cash_paid": ("cash_paid", "cash paid", "payments", "paid", "outflow"),
}


def decode(content_b64):
    try:
        return base64.b64decode(content_b64, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The uploaded file could not be read.") from None


def jsonable(obj):
    """DataFrame/NumPy -> plain JSON (NaN becomes null, dates become YYYY-MM)."""
    if isinstance(obj, pd.DataFrame):
        frame = obj.copy()
        for col in frame.columns:
            if pd.api.types.is_datetime64_any_dtype(frame[col]):
                frame[col] = frame[col].dt.strftime("%Y-%m")
        return json.loads(frame.to_json(orient="records"))
    return json.loads(json.dumps(obj, default=lambda x: None if pd.isna(x) else (x.item() if hasattr(x, "item") else str(x))))


def guess_mapping(columns):
    mapping, used = {}, set()
    for field in ("cash_received", "cash_paid", "date", "revenue", "expenses"):  # cash fields first
        for col in columns:
            name = col.lower().replace("-", " ")
            if col not in used and any(g in name for g in GUESSES[field]) and not (
                    field in ("revenue", "expenses") and "cash" in name):
                mapping[field] = col
                used.add(col)
                break
    return mapping


def preview(filename, content_b64, config):
    app = config["app"]
    raw = read_table(decode(content_b64), filename, app["max_upload_mb"] * 1024 * 1024, app["max_rows"])
    return {"columns": list(raw.columns), "rows": len(raw),
            "sample": json.loads(raw.head(6).fillna("").astype(str).to_json(orient="records")),
            "suggested_mapping": guess_mapping(list(raw.columns))}


def _series(result, history, target, dates):
    actual = [{"date": d, "value": float(v)} for d, v in zip(dates, history[target])]
    out = {"model": result.model, "actual": actual, "forecast": jsonable(result.forecast),
           "comparison": jsonable(result.comparison), "notes": result.notes, "holdout": None}
    if not result.holdout.empty:
        m = metrics(result.holdout.actual, result.holdout.prediction)
        out["holdout"] = {"mae": float(m["MAE"]), "rmse": float(m["RMSE"]), "rows": jsonable(result.holdout)}
    return out


def run(filename, content_b64, mapping, options, config):
    """options: policies, opening_cash, buffer, scenario, loan. Returns results or validation errors."""
    return _compute(filename, content_b64, mapping, options, config)[0]


def report(business, filename, content_b64, mapping, options, config):
    """Build the PDF from a fresh run of the same inputs, so it can never show stale figures."""
    from .reporting import build_report
    result, parts = _compute(filename, content_b64, mapping, options, config)
    if not result["ok"]:
        raise ValueError(" ".join(result["errors"]))
    frames = parts["projections"]
    settings = {"period": f"{result['period']['from']} to {result['period']['to']}", **{
        k: v for k, v in options.items() if v not in (None, "", {}) and k not in ("loan", "scenario")},
        **{k: options[k] for k in ("scenario", "loan") if options.get(k)}}
    summary = dict(result["kpis"])
    summary["Business health score"] = f"{result['health']['score']} / 100 ({result['health']['band']})"
    summary["Loan readiness"] = result["loan_readiness"]["verdict"]
    if "Baseline" in frames:
        summary.update(cash_summary(frames["Baseline"], float(options.get("buffer") or 0)))
    digest = fingerprint({"data": frame_records(parts["frame"]), "options": options})
    return build_report(business, digest, summary, settings, parts["results"], parts["alerts"],
                        frames.get("Baseline"), frames.get("Scenario"), frames.get("With loan"), result["warnings"])


def _compute(filename, content_b64, mapping, options, config):
    app = config["app"]
    raw = read_table(decode(content_b64), filename, app["max_upload_mb"] * 1024 * 1024, app["max_rows"])
    validation = validate_financials(
        raw, mapping, duplicate_policy=options.get("duplicate_policy", "Reject"),
        missing_policy=options.get("missing_policy", "Reject"), invalid_policy=options.get("invalid_policy", "Reject"),
        allow_negative=bool(options.get("allow_negative")), cash_basis=bool(options.get("cash_basis")))
    if not validation.ok:
        return {"ok": False, "errors": validation.errors, "warnings": validation.warnings}, None
    frame, settings = validation.data, config["forecast"]
    dates = frame.date.dt.strftime("%Y-%m").tolist()
    targets = [c for c in ("revenue", "expenses", "cash_received", "cash_paid") if c in frame]
    results = {t: cached_forecast(frame.date, frame[t], settings, True) for t in targets}
    summary = kpis(frame)
    result = {"ok": True, "errors": [], "warnings": validation.warnings,
              "period": {"from": dates[0], "to": dates[-1], "months": len(frame)},
              "kpis": jsonable(summary),
              "forecasts": {t: _series(r, frame, t, dates) for t, r in results.items()},
              "cash": None, "loan": None}

    buffer = float(options.get("buffer") or 0)
    projections, projection_frames = None, {}
    if options.get("opening_cash") is not None and {"cash_received", "cash_paid"} <= set(frame.columns):
        opening = float(options["opening_cash"])
        rc, pm = results["cash_received"], results["cash_paid"]
        widths = balance_error_bands(rc, pm, settings)
        scenario = options.get("scenario") or {}
        loan = options.get("loan") or {}
        baseline = cash_projection(frame, rc, pm, opening, settings, widths=widths)
        projection_frames["Baseline"] = baseline
        if any(float(scenario.get(k) or 0) for k in ("receipts_pct", "payments_pct", "extra_monthly_cost", "delay_months")):
            projection_frames["Scenario"] = cash_projection(frame, rc, pm, opening, settings, scenario=scenario)
        if float(loan.get("principal") or 0) > 0:
            projection_frames["With loan"] = cash_projection(
                frame, rc, pm, opening, settings, scenario=scenario, loan=loan)
        projections = {name: {"rows": jsonable(p[["date", "cash_received", "cash_paid", "net_cash", "closing_cash", "lower", "upper"]]),
                              "summary": jsonable(cash_summary(p, buffer)),
                              "receipts_shifted_beyond_horizon": p.attrs["receipts_shifted_beyond_horizon"]}
                       for name, p in projection_frames.items()}
        result["cash"] = {"buffer": buffer, "opening_cash": opening, "projections": projections}

    loan = options.get("loan") or {}
    if float(loan.get("principal") or 0) > 0:
        start = pd.Timestamp(frame.date.iloc[-1]) + pd.offsets.MonthBegin()
        table = amortization(float(loan["principal"]), float(loan["annual_rate"]), int(loan["months"]), start)
        result["loan"] = {"emi": emi(float(loan["principal"]), float(loan["annual_rate"]), int(loan["months"])),
                          "total_interest": float(table.interest.sum()), "schedule": jsonable(table)}

    alerts = recommendations(frame, results, projection_frames.get("Baseline"), buffer)
    result["alerts"] = jsonable(alerts)
    baseline = projection_frames.get("Baseline")
    result["health"] = jsonable(health_score(frame, baseline.attrs["current_cash"] if baseline is not None else None))
    result["loan_readiness"] = jsonable(loan_readiness(frame, loan, buffer, projection_frames.get("With loan")))
    return result, {"frame": frame, "results": results, "alerts": alerts, "projections": projection_frames}
