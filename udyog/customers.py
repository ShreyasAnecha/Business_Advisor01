"""Customer and product profitability, and late-payment prediction from the owner's own invoices."""
import re
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .ai import money

MIN_ROWS, MIN_CLASS, MAX_ROWS = 60, 10, 5000
FEATURES = ["log_amount", "credit_days", "past_invoices", "past_late_rate", "past_days_late", "overall_late_rate"]


def profitability(invoices, by):
    data = invoices[invoices[by].ne("")]
    if data.empty:
        return []
    total = float(data.amount.sum()) or 1.0
    grouped = data.groupby(by)
    out = pd.DataFrame({"revenue": grouped.amount.sum(), "invoices": grouped.size(), "cost": grouped.cost.sum(min_count=1),
                        "missing_cost": grouped.cost.apply(lambda s: s.isna().any())})
    out["share"] = out.revenue / total * 100
    # A profit is shown only when every invoice in the group has a cost.
    out["profit"] = np.where(out.missing_cost, np.nan, out.revenue - out.cost)
    out["margin"] = np.where(out.revenue > 0, out.profit / out.revenue.replace(0, np.nan) * 100, np.nan)
    out = out.drop(columns=["missing_cost"]).sort_values("revenue", ascending=False).reset_index(names="name")
    return out.astype(object).where(out.notna(), None).to_dict("records")


def _with_outcomes(invoices, as_of):
    data = invoices[invoices.due_date.notna()].copy()
    paid = data.paid_date.notna() & (data.paid_date <= as_of)
    data["open"] = ~paid
    data["late"] = np.where(paid, data.paid_date > data.due_date, data.due_date < as_of)
    # The day the outcome became known: payment, or the day after the due date passed.
    late_known = data.due_date + pd.Timedelta(days=1)
    data["known_on"] = np.where(paid, np.minimum(data.paid_date.fillna(as_of), late_known), late_known)
    data["known_on"] = pd.to_datetime(data.known_on)
    settled = data.paid_date.where(paid, as_of)
    data["days_late"] = (settled - data.due_date).dt.days.clip(lower=0)
    data["days_final_on"] = data.paid_date.where(paid)
    return data.reset_index(drop=True)


def _features(data):
    """Each row sees only outcomes already known on its own invoice date, so nothing leaks from the future."""
    out = pd.DataFrame({"log_amount": np.log1p(data.amount.abs()),
                        "credit_days": (data.due_date - data.date).dt.days.clip(lower=0).astype(float)})
    when, known = data.date.to_numpy(), data.known_on.to_numpy()
    late, days = data.late.to_numpy(dtype=float), data.days_late.to_numpy(dtype=float)
    final = data.days_final_on.to_numpy()
    order = np.argsort(known, kind="stable")
    cumulative = np.concatenate([[0.0], np.cumsum(late[order])])
    counts = np.searchsorted(known[order], when, side="left")
    overall = (cumulative[counts] + 1) / (counts + 2)
    past_n, past_rate, past_days = np.zeros(len(data)), np.zeros(len(data)), np.zeros(len(data))
    for index in data.groupby("customer").indices.values():
        for i in index:
            mask = known[index] < when[i]
            n = int(mask.sum())
            past_n[i] = n
            past_rate[i] = (late[index][mask].sum() + 2 * overall[i]) / (n + 2)  # small samples lean on the average
            done = final[index] < when[i]
            past_days[i] = days[index][done].mean() if done.any() else 0.0
    out["past_invoices"], out["past_late_rate"] = np.log1p(past_n), past_rate
    out["past_days_late"], out["overall_late_rate"] = past_days, overall
    return out[FEATURES]


def _model():
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=0.5))


def late_payments(invoices, as_of):
    invoices = invoices[invoices.date <= as_of].tail(MAX_ROWS)
    data = _with_outcomes(invoices, as_of)
    if data.empty:
        return None
    features = _features(data)
    known = (data.known_on <= as_of).to_numpy()
    labels = data.late.to_numpy(dtype=bool)
    rate = float(labels[known].mean()) if known.any() else None
    result = {"as_of": as_of.strftime("%Y-%m-%d"), "learned_from": int(known.sum()), "late_rate": rate,
              "method": "Customer payment history", "evaluation": None, "notes": []}
    probability = features.past_late_rate.to_numpy().copy()
    positions = np.flatnonzero(known)
    enough = len(positions) >= MIN_ROWS and min(labels[known].sum(), (~labels[known]).sum()) >= MIN_CLASS
    if enough:
        # Test on the most recent quarter, training only on outcomes known before it began.
        cut = data.date.iloc[positions].quantile(0.75)
        train = np.flatnonzero(known & (data.known_on < cut).to_numpy())
        test = np.flatnonzero(known & (data.date >= cut).to_numpy())
        if len(test) >= 15 and len(np.unique(labels[train])) == 2 and len(np.unique(labels[test])) == 2:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                scored = _model().fit(features.iloc[train], labels[train]).predict_proba(features.iloc[test])[:, 1]
                fitted = _model().fit(features.iloc[positions], labels[positions])
            guess, truth = scored >= 0.5, labels[test]
            majority = labels[train].mean() >= 0.5
            habit = features.past_late_rate.to_numpy()[test]
            tp = int((guess & truth).sum())
            auc, habit_auc = float(roc_auc_score(truth, scored)), float(roc_auc_score(truth, habit))
            result["evaluation"] = {
                "trained_on": len(train), "tested_on": len(test), "accuracy": float((guess == truth).mean()),
                "baseline_accuracy": float((truth == majority).mean()), "auc": auc, "history_auc": habit_auc,
                "precision": tp / int(guess.sum()) if guess.any() else None, "recall": tp / int(truth.sum())}
            if auc >= habit_auc:
                probability = fitted.predict_proba(features)[:, 1]
                result["method"] = "Logistic regression on your invoices"
            else:
                result["notes"].append("The trained model did not beat simple customer history on recent invoices, so customer history is used.")
    if not result["evaluation"]:
        result["notes"].append(f"At least {MIN_ROWS} invoices with known outcomes, both on time and late, are needed to train and test a model. "
                               "Until then the estimate is each customer's own late rate.")
    settled = data[~data.open]
    delays = settled.groupby("customer").days_late.mean()
    typical = float(settled.days_late.mean()) if len(settled) else 0.0
    rows = []
    for i in np.flatnonzero(data.open.to_numpy()):
        row = data.iloc[i]
        overdue = max(0, (as_of - row.due_date).days)
        delay = float(delays.get(row.customer, typical))
        chance = 1.0 if overdue else float(probability[i])
        expected = row.due_date + pd.Timedelta(days=round(delay))
        rows.append({"invoice_id": row.invoice_id, "customer": row.customer, "amount": float(row.amount),
                     "due_date": row.due_date.strftime("%Y-%m-%d"), "days_overdue": overdue, "late_probability": chance,
                     "typical_days_late": round(delay), "expected_date": expected.strftime("%Y-%m-%d") if expected > as_of else None,  # already later than usual
                     "action": _action(overdue, chance)})
    rows.sort(key=lambda r: (-(r["days_overdue"] > 0), -r["late_probability"] * r["amount"]))
    result["open"] = rows[:200]
    result["open_count"] = len(rows)
    result["open_total"] = float(sum(r["amount"] for r in rows))
    result["overdue_total"] = float(sum(r["amount"] for r in rows if r["days_overdue"]))
    result["at_risk_total"] = float(sum(r["amount"] * r["late_probability"] for r in rows if not r["days_overdue"]))
    habits = data[known].groupby("customer").agg(invoices=("late", "size"), late_rate=("late", "mean"), days=("days_late", "mean"))
    result["customers"] = [{"name": n, "invoices": int(r.invoices), "late_rate": float(r.late_rate), "average_days_late": float(r.days)}
                           for n, r in habits.sort_values(["late_rate", "invoices"], ascending=False).head(15).iterrows()]
    return result


def _action(overdue, chance):
    if overdue > 45:
        return "Call the owner and agree a written payment date"
    if overdue > 0:
        return "Send a payment reminder today"
    if chance >= 0.6:
        return "Confirm the payment date before it is due"
    return "Send the usual reminder on the due date"


def analyse(invoices, meta, as_of=None):
    if as_of is None:
        seen = pd.concat([invoices.date, invoices.paid_date.dropna()]).max()
        as_of = min(seen, pd.Timestamp.today().normalize())
    customers, products = profitability(invoices, "customer"), profitability(invoices, "product")
    findings = []
    if len(customers) > 2 and customers[0]["share"] >= 30 and not re.search(r"walk-?in|counter|cash sale", customers[0]["name"], re.I):
        findings.append(f"{customers[0]['name']} brings in {customers[0]['share']:.0f}% of sales. Losing this customer would hurt, so protect the relationship and widen the base.")
    priced = [p for p in products if p["margin"] is not None]
    if len(priced) > 1:
        low, high = min(priced, key=lambda p: p["margin"]), max(priced, key=lambda p: p["margin"])
        findings.append(f"{high['name']} earns the best margin ({high['margin']:.0f}%) and {low['name']} the lowest ({low['margin']:.0f}%). Review the price or cost of {low['name']}.")
    payments = late_payments(invoices, as_of) if meta["due"] and meta["payments"] else None
    if payments and payments["overdue_total"]:
        findings.append(f"{money(payments['overdue_total'], 'Rs')} is already overdue. Collecting it is usually cheaper than borrowing.")
    notes = list(meta["notes"])
    if payments is None:
        notes.append("Add due date and paid date columns to see late-payment predictions.")
    return {"period": {"from": invoices.date.min().strftime("%Y-%m-%d"), "to": invoices.date.max().strftime("%Y-%m-%d")},
            "invoices": len(invoices), "revenue": float(invoices.amount.sum()), "customers": customers[:25],
            "products": products[:25], "payments": payments, "findings": findings, "notes": notes}
