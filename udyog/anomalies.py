"""Retrospective, multifeature transaction screening; no fraud probabilities."""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler


def screen_transactions(transactions, settings):
    out = transactions.copy()
    if out.empty:
        return out, "No transactions supplied."
    absolute = out.amount.abs()
    features = pd.DataFrame({"log_amount": np.log1p(absolute), "direction": np.sign(out.amount)})
    baseline = float(absolute.median())
    local_median = pd.Series(baseline, index=out.index)
    for col in ("vendor", "category"):
        if col in out and out[col].ne("").any():
            labels = out[col].replace("", "[unmapped]")
            features[f"{col}_frequency"] = labels.map(labels.value_counts(normalize=True))
            medians = absolute.groupby(labels).transform("median")
            features[f"{col}_amount_deviation"] = (absolute - medians).abs() / (medians.abs() + 1.0)
            if col == "vendor":
                local_median = medians
    if "date" in out:
        day = out.date.dt.dayofweek
        features["weekday_frequency"] = day.map(day.value_counts(normalize=True))
        features["daily_transaction_count"] = out.date.dt.normalize().map(out.date.dt.normalize().value_counts())
    duplicate = pd.Series(False, index=out.index)
    if "transaction_id" in out:
        duplicate |= out.transaction_id.ne("") & out.transaction_id.duplicated(keep=False)
    # Don't call repeated amounts alone duplicates.
    if "date" in out:
        has_context = out.vendor.ne("") | out.description.ne("")
        duplicate |= has_context & out.duplicated(["date", "amount", "vendor", "description"], keep=False)
    enough = len(out) >= settings["minimum_rows"]
    if enough:
        transformed = RobustScaler().fit_transform(features)
        model = IsolationForest(n_estimators=settings["trees"], contamination=settings["review_fraction"],
                                random_state=settings["random_seed"], n_jobs=1)
        model.fit(transformed)
        raw = -model.score_samples(transformed)
        out["unusualness_percentile"] = pd.Series(raw, index=out.index).rank(pct=True) * 100
        out["model_flag"] = model.predict(transformed) == -1
        note = (f"Isolation Forest fitted to {len(out)} uploaded transactions and {features.shape[1]} features. "
                "This is retrospective screening; percentiles rank this batch and are not fraud probabilities. "
                "The review fraction controls sensitivity, not an estimated fraud rate.")
    else:
        out["unusualness_percentile"] = np.nan
        out["model_flag"] = False
        note = f"Only duplicate checks are active: {len(out)} rows supplied; {settings['minimum_rows']} required for the configured model."
    out["possible_duplicate"] = duplicate
    # A one-off payee with a large amount is worth a look even when the model ranks other rows higher.
    rare = pd.Series(False, index=out.index)
    if enough and "vendor" in out and out.vendor.ne("").any():
        count = out.groupby("vendor").vendor.transform("size")
        rare = out.vendor.ne("") & (count <= 2) & (absolute >= absolute.quantile(0.75))
    out["flagged"] = out.model_flag | duplicate | rare
    reasons = []
    for i, row in out.iterrows():
        items = []
        if duplicate.loc[i]:
            items.append("Repeated ID or matching dated transaction; verify against source")
        if row.model_flag:
            items.append("Unusual multifeature pattern within this upload")
        if rare.loc[i]:
            items.append("Large amount for a vendor seen only once or twice")
        if row.flagged:
            items.append(f"Amount magnitude {absolute.loc[i]:,.2f}; comparison median {local_median.loc[i]:,.2f}")
        reasons.append(". ".join(items) if items else "No configured flag")
    out["review_reason"] = reasons
    return out, note


def reviewed_metrics(screened, decisions):
    if screened.empty or not decisions:
        return {}
    labels = screened.row_id.map(decisions)
    reviewed = labels.isin(["Valid", "Confirmed anomaly"])
    if not reviewed.any():
        return {}
    truth = labels[reviewed].eq("Confirmed anomaly")
    prediction = screened.loc[reviewed, "flagged"]
    tp, fp, fn = int((truth & prediction).sum()), int((~truth & prediction).sum()), int((truth & ~prediction).sum())
    return {"Reviewed": int(reviewed.sum()), "Precision": tp / (tp + fp) if tp + fp else None,
            "Recall": tp / (tp + fn) if tp + fn else None,
            "False positives": fp, "False negatives": fn}
