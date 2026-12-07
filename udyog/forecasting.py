"""Comparable rolling backtests, untouched holdout and empirical error bands."""
from dataclasses import dataclass, field
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tools.sm_exceptions import ConvergenceWarning


@dataclass
class ForecastResult:
    model: str
    forecast: pd.DataFrame
    comparison: pd.DataFrame = field(default_factory=pd.DataFrame)
    validation: pd.DataFrame = field(default_factory=pd.DataFrame)
    holdout: pd.DataFrame = field(default_factory=pd.DataFrame)
    notes: list[str] = field(default_factory=list)


def predict(values, horizon, model, season=12, nonnegative=True):
    y = np.asarray(values, dtype=float)
    if not len(y) or not np.isfinite(y).all():
        raise ValueError("Forecast input must be finite and non-empty.")
    if model == "Last value":
        result = np.repeat(y[-1], horizon)
    elif model == "Linear trend":
        slope, intercept = np.polyfit(np.arange(len(y)), y, 1)
        result = slope * np.arange(len(y), len(y) + horizon) + intercept
    elif model == "Seasonal naive":
        if len(y) < season:
            raise ValueError("Insufficient history for seasonal naive.")
        result = np.resize(y[-season:], horizon)
    elif model in ("ETS trend", "ETS seasonal"):
        seasonal = "add" if model == "ETS seasonal" else None
        if seasonal and len(y) < 2 * season:
            raise ValueError("Two full seasonal cycles are required.")
        if np.ptp(y) == 0:
            result = np.repeat(y[-1], horizon)
        else:
            # Scale amounts for numerical stability; rescale predictions back to currency.
            scale = max(float(np.max(np.abs(y))), 1.0)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                warnings.simplefilter("error", ConvergenceWarning)
                fitted = ExponentialSmoothing(y / scale, trend="add", damped_trend=True,
                    seasonal=seasonal, seasonal_periods=season if seasonal else None,
                    initialization_method="estimated").fit(optimized=True)
            if getattr(fitted, "mle_retvals", {}).get("success") is False:
                raise ValueError("ETS optimizer did not converge.")
            result = np.asarray(fitted.forecast(horizon), dtype=float) * scale
    else:
        raise ValueError(f"Unknown model: {model}")
    if not np.isfinite(result).all():
        raise ValueError("Model produced non-finite predictions.")
    return np.maximum(result, 0) if nonnegative else result


def error_width(errors, coverage, min_samples):
    errors = np.asarray(errors, dtype=float)
    errors = errors[np.isfinite(errors)]
    if len(errors) < min_samples:
        return np.nan
    # Descriptive rolling-error quantile, not an IID/conformal coverage guarantee.
    return float(np.quantile(np.abs(errors), coverage, method="higher"))


def metrics(actual, predicted):
    err = np.asarray(actual) - np.asarray(predicted)
    return {"MAE": float(np.mean(np.abs(err))), "RMSE": float(np.sqrt(np.mean(err ** 2)))}


def forecast_series(dates, values, settings, nonnegative=True):
    y = np.asarray(values, dtype=float)
    dates = pd.DatetimeIndex(dates)
    horizon = int(settings["horizon"])
    holdout_n = int(settings["holdout"])
    season = int(settings["seasonal_period"])
    if len(y) < 2 or not np.isfinite(y).all():
        raise ValueError("At least two finite monthly observations are required.")
    if horizon < 1 or holdout_n < 1:
        raise ValueError("Forecast horizon and holdout must be positive.")
    expected = pd.date_range(dates[0], periods=len(dates), freq="MS")
    if not dates.equals(expected):
        raise ValueError("Forecast dates must be consecutive, ascending month starts.")
    future = pd.date_range(dates[-1] + pd.offsets.MonthBegin(), periods=horizon, freq="MS")
    min_required = {"Last value": 2, "Linear trend": 3, "ETS trend": 6,
                    "Seasonal naive": season, "ETS seasonal": 2 * season}
    training_n = len(y) - holdout_n
    eligible, rows, notes = [], [], []
    for name in settings["models"]:
        minimum = max(settings["min_train"], min_required[name])
        if training_n >= minimum + settings["min_origins"]:
            eligible.append(name)
        else:
            rows.append({"Model": name, "Status": "Insufficient history", "CV MAE": np.nan,
                         "CV RMSE": np.nan, "Predictions": 0})
    if not eligible:
        pred = predict(y, horizon, "Last value", season, nonnegative)
        notes.append("Not validated: too little history for the configured training, validation and holdout windows. Last-value baseline only.")
        frame = pd.DataFrame({"date": future, "prediction": pred, "lower": np.nan,
                              "upper": np.nan, "calibration_n": 0})
        return ForecastResult("Last value (unvalidated)", frame, pd.DataFrame(rows), notes=notes)
    # All candidates use exactly the same training origins and target points.
    start = max(settings["min_train"], *(min_required[m] for m in eligible))
    origins = list(range(start, training_n))[-int(settings["max_origins"]):]
    validation_by_model = {}
    for name in eligible:
        records = []
        try:
            for origin in origins:
                h = min(horizon, training_n - origin)
                predictions = predict(y[:origin], h, name, season, nonnegative)
                for step, value in enumerate(predictions, 1):
                    records.append({"origin": origin, "step": step,
                        "date": dates[origin + step - 1], "actual": y[origin + step - 1],
                        "prediction": value, "error": y[origin + step - 1] - value})
            # Check only pre-holdout training data during candidate selection.
            predict(y[:training_n], holdout_n, name, season, nonnegative)
            frame = pd.DataFrame(records)
            measured = metrics(frame.actual, frame.prediction)
            rows.append({"Model": name, "Status": "Evaluated", "CV MAE": measured["MAE"],
                         "CV RMSE": measured["RMSE"], "Predictions": len(frame)})
            validation_by_model[name] = frame
        except Exception as exc:
            rows.append({"Model": name, "Status": f"Fit failed: {type(exc).__name__}",
                         "CV MAE": np.nan, "CV RMSE": np.nan, "Predictions": 0})
    comparison = pd.DataFrame(rows).sort_values("CV MAE", na_position="last").reset_index(drop=True)
    successful = comparison.loc[comparison.Status.eq("Evaluated")]
    if successful.empty:
        raise ValueError("All selected models failed. Include the Last value baseline and review inputs.")
    selected = str(successful.iloc[0]["Model"])
    validation = validation_by_model[selected]
    try:
        final_prediction = predict(y, horizon, selected, season, nonnegative)
    except Exception as exc:
        raise ValueError(f"Selected model {selected} could not be refitted on all history ({type(exc).__name__}). "
                         "Review the data or deselect that candidate; no substitute forecast has been fabricated.") from exc
    widths, counts = [], []
    for step in range(1, horizon + 1):
        residuals = validation.loc[validation.step.eq(step), "error"]
        counts.append(len(residuals))
        widths.append(error_width(residuals, settings["interval_coverage"], settings["min_interval_samples"]))
    widths = np.asarray(widths)
    lower = final_prediction - widths
    if nonnegative:
        lower = np.maximum(lower, 0)
    final = pd.DataFrame({"date": future, "prediction": final_prediction,
        "lower": lower, "upper": final_prediction + widths, "calibration_n": counts})
    # Holdout does not influence model selection or error-band calibration.
    test_prediction = predict(y[:training_n], holdout_n, selected, season, nonnegative)
    test = pd.DataFrame({"date": dates[training_n:], "step": np.arange(1, holdout_n + 1),
                         "actual": y[training_n:], "prediction": test_prediction})
    test_widths = np.array([error_width(validation.loc[validation.step.eq(step), "error"],
        settings["interval_coverage"], settings["min_interval_samples"]) for step in test.step])
    test["lower"] = test_prediction - test_widths
    if nonnegative:
        test["lower"] = test["lower"].clip(lower=0)
    test["upper"] = test_prediction + test_widths
    test["covered"] = [None if not np.isfinite(w) else bool(lo <= actual <= hi)
        for w, lo, hi, actual in zip(test_widths, test.lower, test.upper, test.actual)]
    notes.append(f"Model selected by rolling-validation MAE across {len(origins)} origins; final {holdout_n} months kept out of selection. Final model refitted on all {len(y)} months.")
    notes.append("Bands use historical forecast errors by horizon. Time dependence and small samples mean nominal coverage is not guaranteed.")
    if np.isnan(widths).any():
        notes.append("Some horizons lack enough calibration errors; their uncertainty bands are unavailable.")
    return ForecastResult(selected, final, comparison, validation, test, notes)


def balance_error_bands(receipts, payments, settings):
    """Use paired cumulative net errors; retain receipt/payment error dependence."""
    if receipts.validation.empty or payments.validation.empty:
        return {}
    joint = receipts.validation.merge(payments.validation, on=["origin", "step"], suffixes=("_in", "_out"))
    joint = joint.sort_values(["origin", "step"])
    joint["net_error"] = joint.error_in - joint.error_out
    joint["cumulative_error"] = joint.groupby("origin").net_error.cumsum()
    return {int(h): error_width(group.cumulative_error, settings["interval_coverage"],
                               settings["min_interval_samples"])
            for h, group in joint.groupby("step")}
