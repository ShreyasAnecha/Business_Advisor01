"""Cash accounting, editable scenarios, affordability and traceable alerts."""
import numpy as np
import pandas as pd


def kpis(frame):
    revenue, expenses = float(frame.revenue.sum()), float(frame.expenses.sum())
    latest, previous = frame.iloc[-1], frame.iloc[-2]
    return {"Total revenue": revenue, "Total expenses": expenses, "Estimated profit": revenue - expenses,
        "Period margin (%)": (revenue - expenses) / revenue * 100 if revenue != 0 else None,
        "Latest revenue growth (%)": (latest.revenue / previous.revenue - 1) * 100 if previous.revenue != 0 else None,
        "Months supplied": len(frame)}


def emi(principal, annual_rate, months):
    if principal < 0 or annual_rate < 0 or months < 1:
        raise ValueError("Principal and rate must be nonnegative; tenure must be positive.")
    r = annual_rate / 1200
    return float(principal / months if r == 0 else principal * r / (1 - (1 + r) ** -months))


def amortization(principal, annual_rate, months, start_date):
    payment = emi(principal, annual_rate, months)
    balance = float(principal)
    rows = []
    for i, date in enumerate(pd.date_range(start_date, periods=months, freq="MS"), 1):
        interest = balance * annual_rate / 1200
        total = min(payment, balance + interest)
        capital = total - interest
        balance = max(0.0, balance - capital)
        rows.append({"month": i, "date": date, "payment": total, "interest": interest,
                     "principal": capital, "remaining": balance})
    return pd.DataFrame(rows)


def cash_projection(frame, receipts, payments, opening_cash, settings, *, adjustments=None,
                    scenario=None, loan=None, widths=None):
    if not {"cash_received", "cash_paid"}.issubset(frame.columns):
        raise ValueError("Cash receipts and payments (or an explicit cash-basis declaration) are required.")
    scenario = scenario or {}
    current = float(opening_cash + (frame.cash_received - frame.cash_paid).sum())
    incoming = receipts.forecast.prediction.to_numpy().copy()
    outgoing = payments.forecast.prediction.to_numpy().copy()
    incoming *= 1 + float(scenario.get("receipts_pct", 0)) / 100
    outgoing = outgoing * (1 + float(scenario.get("payments_pct", 0)) / 100) + float(scenario.get("extra_monthly_cost", 0))
    h = len(incoming)
    delay = int(scenario.get("delay_months", 0))
    delayed_beyond = float(incoming[-min(delay, h):].sum()) if delay else 0.0
    if delay:
        incoming = np.concatenate([np.zeros(delay), incoming])[:h]
    out = pd.DataFrame({"date": receipts.forecast.date, "cash_received": incoming, "cash_paid": outgoing,
                        "extra_receipts": 0.0, "extra_payments": 0.0, "loan_proceeds": 0.0,
                        "loan_spend": 0.0, "new_emi": 0.0, "existing_emi": 0.0})
    if adjustments is not None and not adjustments.empty:
        adj = adjustments.copy()
        adj["date"] = pd.to_datetime(adj["date"]).dt.to_period("M").dt.to_timestamp()
        grouped = adj.groupby("date")[["extra_receipts", "extra_payments"]].sum()
        for col in ("extra_receipts", "extra_payments"):
            out[col] = out.date.map(grouped[col]).fillna(0).astype(float)
    loan = loan or {}
    principal = float(loan.get("principal", 0))
    existing = float(loan.get("existing_emi", 0))
    if not loan.get("existing_in_paid", True):
        out["existing_emi"] = existing
    if principal:
        tenure = int(loan["months"])
        monthly = emi(principal, float(loan["annual_rate"]), tenure)
        out.loc[0, "loan_proceeds"] = principal
        out.loc[0, "loan_spend"] = float(loan.get("upfront_spend", principal))
        # Installment 1 is assumed in the first forecast month, documented in UI.
        out.loc[:min(tenure, h) - 1, "new_emi"] = monthly
    out["net_cash"] = (out.cash_received + out.extra_receipts + out.loan_proceeds - out.cash_paid
        - out.extra_payments - out.loan_spend - out.new_emi - out.existing_emi)
    out["closing_cash"] = current + out.net_cash.cumsum()
    band = np.array([(widths or {}).get(step, np.nan) for step in range(1, h + 1)])
    out["lower"] = out.closing_cash - band
    out["upper"] = out.closing_cash + band
    out.attrs["current_cash"] = current
    out.attrs["receipts_shifted_beyond_horizon"] = delayed_beyond
    return out


def cash_summary(projection, buffer):
    below = projection.loc[projection.closing_cash < buffer]
    return {"Current cash": projection.attrs.get("current_cash"),
        "Lowest projected cash": float(projection.closing_cash.min()),
        "Closing cash at horizon": float(projection.closing_cash.iloc[-1]),
        "Buffer shortfall": max(0.0, float(buffer - projection.closing_cash.min())),
        "First month below buffer": None if below.empty else below.iloc[0].date.strftime("%Y-%m")}


def recommendations(frame, forecasts, projection=None, buffer=0, anomalies=None):
    items = []
    latest, prev = frame.iloc[-1], frame.iloc[-2]
    revenue_change, expense_change = float(latest.revenue - prev.revenue), float(latest.expenses - prev.expenses)
    profit_change = revenue_change - expense_change
    if profit_change < 0:
        items.append({"Priority": "Review", "Finding": "Latest monthly profit declined",
            "Evidence": f"Revenue change {revenue_change:,.2f}; expense change {expense_change:,.2f}; profit change {profit_change:,.2f}.",
            "Action": "Inspect the revenue change and the expense categories contributing to it."})
    if latest.revenue - latest.expenses < 0:
        items.append({"Priority": "Review", "Finding": "Latest month has an operating loss",
            "Evidence": f"Revenue {latest.revenue:,.2f}; expenses {latest.expenses:,.2f}.",
            "Action": "Compare controllable costs and pricing assumptions in the scenario simulator."})
    if projection is not None:
        summary = cash_summary(projection, buffer)
        if summary["First month below buffer"]:
            items.append({"Priority": "Cash alert", "Finding": "Projected cash falls below your buffer",
                "Evidence": f"First month {summary['First month below buffer']}; maximum buffer shortfall {summary['Buffer shortfall']:,.2f}.",
                "Action": "Review the monthly receipts, payments and additional commitments; compare collection and cost scenarios."})
    if anomalies is not None and not anomalies.empty:
        flagged = int(anomalies.flagged.sum())
        items.append({"Priority": "Review" if flagged else "Information", "Finding": "Transaction review queue",
            "Evidence": f"{flagged} of {len(anomalies)} transactions flagged under your current settings.",
            "Action": "Review supporting records and record a decision. A flag alone does not establish fraud."})
    if any("unvalidated" in r.model for r in forecasts.values()):
        items.append({"Priority": "Data", "Finding": "Some forecasts cannot be validated",
            "Evidence": "Available history is shorter than the configured validation windows.",
            "Action": "Supply more historical periods or use the displayed baseline as a limited illustration."})
    if not items:
        items.append({"Priority": "Information", "Finding": "No configured alert triggered",
            "Evidence": "Current data and assumptions did not trigger the available checks.",
            "Action": "Continue reconciling uploaded records and compare forecasts with actual outcomes."})
    return pd.DataFrame(items)
