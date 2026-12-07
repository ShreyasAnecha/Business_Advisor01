from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from udyog.forecasting import forecast_series, predict, balance_error_bands
from udyog.finance import cash_projection, cash_summary, emi, amortization, kpis


def test_model_comparison_and_holdout_are_chronological(financials, config):
    settings = {**config["forecast"], "models": ["Last value", "Linear trend", "ETS trend"]}
    result = forecast_series(financials.date, financials.revenue, settings)
    assert len(result.forecast) == settings["horizon"]
    assert result.holdout.date.min() > result.validation.date.max()
    assert result.comparison.loc[result.comparison.Status.eq("Evaluated"), "Predictions"].nunique() == 1
    changed = financials.revenue.copy()
    changed.iloc[-settings["holdout"]:] *= 20
    changed_result = forecast_series(financials.date, changed, settings)
    assert result.model == changed_result.model
    pd.testing.assert_frame_equal(result.comparison, changed_result.comparison)
    assert changed_result.holdout.actual.max() > result.holdout.actual.max()


def test_short_history_has_no_fake_confidence(config):
    result = forecast_series(pd.date_range("2025-01-01", periods=2, freq="MS"), [100, 200], config["forecast"])
    assert "unvalidated" in result.model
    assert result.forecast.lower.isna().all()
    assert result.forecast.prediction.eq(200).all()
    assert result.holdout.empty


def test_zero_series_and_nonnegative_projection(config, financials):
    result = forecast_series(financials.date, np.zeros(len(financials)), config["forecast"])
    assert result.forecast.prediction.eq(0).all()
    assert np.all(predict([20, 10, 0], 5, "Linear trend") >= 0)
    assert np.any(predict([20, 10, 0], 5, "Linear trend", nonnegative=False) < 0)


def test_seasonal_models_require_history(config):
    dates = pd.date_range("2025-01-01", periods=16, freq="MS")
    result = forecast_series(dates, np.arange(16) + 10, config["forecast"])
    row = result.comparison.set_index("Model").loc["ETS seasonal"]
    assert row.Status == "Insufficient history"


def test_date_gaps_rejected_by_forecast(config):
    with pytest.raises(ValueError):
        forecast_series(pd.to_datetime(["2025-01-01", "2025-03-01"]), [100, 200], config["forecast"])


def sample_cash():
    frame = pd.DataFrame({"cash_received": [100., 120.], "cash_paid": [80., 90.]})
    dates = pd.date_range("2025-03-01", periods=3, freq="MS")
    incoming = SimpleNamespace(forecast=pd.DataFrame({"date": dates, "prediction": [120., 120., 120.]}))
    outgoing = SimpleNamespace(forecast=pd.DataFrame({"date": dates, "prediction": [90., 90., 90.]}))
    return frame, incoming, outgoing


def test_cash_balance_and_delay_conserve_receipts():
    frame, incoming, outgoing = sample_cash()
    baseline = cash_projection(frame, incoming, outgoing, 1000, {})
    assert baseline.attrs["current_cash"] == 1050
    assert baseline.closing_cash.tolist() == [1080, 1110, 1140]
    delayed = cash_projection(frame, incoming, outgoing, 1000, {}, scenario={"delay_months": 1})
    assert delayed.cash_received.tolist() == [0, 120, 120]
    assert delayed.attrs["receipts_shifted_beyond_horizon"] == 120
    assert delayed.closing_cash.iloc[-1] == baseline.closing_cash.iloc[-1] - 120


def test_loan_does_not_double_count_existing_repayments_and_stops_at_tenure():
    frame, incoming, outgoing = sample_cash()
    loan = {"principal": 1200, "annual_rate": 0, "months": 1, "upfront_spend": 1200,
            "existing_emi": 50, "existing_in_paid": True}
    projected = cash_projection(frame, incoming, outgoing, 1000, {}, loan=loan)
    assert projected.new_emi.tolist() == [1200, 0, 0]
    assert projected.existing_emi.sum() == 0
    other = cash_projection(frame, incoming, outgoing, 1000, {}, loan={**loan, "existing_in_paid": False})
    assert projected.closing_cash.iloc[-1] - other.closing_cash.iloc[-1] == 150


def test_extra_commitments_and_alert_month():
    frame, incoming, outgoing = sample_cash()
    extra = pd.DataFrame({"date": [pd.Timestamp("2025-04-15")], "extra_receipts": [0.], "extra_payments": [1500.]})
    projection = cash_projection(frame, incoming, outgoing, 1000, {}, adjustments=extra)
    summary = cash_summary(projection, 0)
    assert summary["First month below buffer"] == "2025-04"
    assert summary["Buffer shortfall"] == 390


def test_emi_and_amortization():
    assert emi(12000, 0, 12) == 1000
    schedule = amortization(100000, 12, 12, "2025-01-01")
    assert schedule.principal.sum() == pytest.approx(100000)
    assert schedule.remaining.iloc[-1] == pytest.approx(0, abs=1e-7)
    with pytest.raises(ValueError):
        emi(100, -1, 12)


def test_period_margin_not_last_month_margin():
    frame = pd.DataFrame({"revenue": [100, 300], "expenses": [50, 290]})
    assert kpis(frame)["Period margin (%)"] == 15


def test_paired_balance_uncertainty_preserves_covariance(config):
    records = pd.DataFrame({"origin": np.repeat(np.arange(6), 2), "step": np.tile([1, 2], 6), "error": np.tile([100., 200.], 6)})
    a = SimpleNamespace(validation=records)
    assert balance_error_bands(a, a, config["forecast"]) == {1: 0, 2: 0}


def test_nonconverged_candidate_is_excluded(monkeypatch, financials, config):
    import warnings
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    class FailingETS:
        def __init__(self, *args, **kwargs):
            pass
        def fit(self, **kwargs):
            warnings.warn("Optimization failed", ConvergenceWarning)
    monkeypatch.setattr("udyog.forecasting.ExponentialSmoothing", FailingETS)
    result = forecast_series(financials.date, financials.revenue,
        {**config["forecast"], "models": ["Last value", "ETS trend"]})
    assert result.model == "Last value"
    assert result.comparison.set_index("Model").loc["ETS trend", "Status"].startswith("Fit failed")
