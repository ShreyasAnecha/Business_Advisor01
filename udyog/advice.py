"""Transparent, rule-based advice: health score, loan readiness and tax/payment reminders.

Every score lists its evidence and thresholds. These are planning aids, not a credit rating, a bank
decision or tax advice.
"""
import calendar
from datetime import date, timedelta

import pandas as pd

from .finance import emi

SAFE_DSCR = 1.25


def _scale(value, zero, full):
    return float(max(0.0, min(1.0, (value - zero) / (full - zero))) * 100)


def health_score(frame, current_cash=None):
    recent, year = frame.tail(6), frame.tail(12)
    checks = []

    def add(name, weight, score, evidence, target, action):
        checks.append({"name": name, "weight": weight, "score": round(score), "evidence": evidence, "target": target, "action": action})

    revenue, expenses = float(recent.revenue.sum()), float(recent.expenses.sum())
    if revenue > 0:
        margin = (revenue - expenses) / revenue * 100
        add("Profit margin", 30, _scale(margin, 0, 15), f"{margin:.1f}% over the last {len(recent)} months",
            "15% or more earns full marks", "Review your lowest-margin products and largest cost lines")
    if len(frame) >= 18:
        before, label = float(frame.revenue.iloc[-18:-12].sum()), "the same 6 months last year"
    elif len(frame) >= 12:
        before, label = float(frame.revenue.iloc[-12:-6].sum()), "the previous 6 months"
    else:
        before, label = 0.0, ""
    if before > 0:
        growth = (revenue / before - 1) * 100
        add("Sales growth", 20, _scale(growth, -20, 10), f"{growth:+.1f}% against {label}",
            "10% growth or more earns full marks", "Find which customers or products slipped and follow up")
    losses = int((year.revenue < year.expenses).sum())
    add("Loss-making months", 20, _scale(-losses / len(year), -0.5, 0), f"{losses} of the last {len(year)} months",
        "No loss-making months earns full marks", "Plan costs ahead of your weak season")
    if "cash_received" in frame:
        paid = float(year.cash_paid.mean())
        if current_cash is not None and paid > 0:
            months = current_cash / paid
            add("Cash reserve", 20, _scale(months, 0, 3), f"Cash covers {max(0, months):.1f} months of payments",
                "3 months or more earns full marks", "Build a reserve before taking on new fixed costs")
        billed = float(year.revenue.sum())
        # With a cash-basis declaration the columns are identical and say nothing about collections.
        if billed > 0 and not year.cash_received.equals(year.revenue):
            collected = float(year.cash_received.sum()) / billed * 100
            add("Collections", 10, _scale(collected, 75, 98), f"{collected:.0f}% of the last {len(year)} months' sales collected",
                "98% or more earns full marks", "Chase overdue invoices and shorten credit terms")
    total = sum(c["weight"] for c in checks)
    score = round(sum(c["weight"] * c["score"] for c in checks) / total)
    band = "Strong" if score >= 75 else "Steady" if score >= 50 else "Needs attention"
    return {"score": score, "band": band, "checks": checks,
            "note": f"Rule-based score from {len(checks)} checks on your own figures. It is not a credit rating."}


def _principal(payment, annual_rate, months):
    return payment / emi(1.0, annual_rate, months) if payment > 0 else 0.0


def loan_readiness(frame, loan=None, buffer=0, loan_projection=None):
    """Repayment capacity from the last 12 months. A lender will apply its own rules."""
    loan = loan or {}
    year = frame.tail(12)
    surplus = float((year.revenue - year.expenses).mean())
    existing = float(loan.get("existing_emi") or 0)
    # If existing instalments are not already inside expenses they still have to be paid from the surplus.
    free = surplus - (0 if loan.get("existing_in_paid", True) else existing)
    rate, months = float(loan.get("annual_rate") or 12), int(loan.get("months") or 36)
    capacity = max(0.0, free / SAFE_DSCR)
    checks = []

    def add(name, status, evidence, action):
        checks.append({"name": name, "status": status, "evidence": evidence, "action": action})

    principal = float(loan.get("principal") or 0)
    dscr = None
    if principal > 0:
        payment = emi(principal, rate, months)
        dscr = free / payment if payment else None
        add("Repayment cover", "pass" if dscr >= SAFE_DSCR else "watch" if dscr >= 1 else "fail",
            f"Average monthly surplus is {dscr:.2f} times the new EMI; this check looks for {SAFE_DSCR}",
            "Borrow less or choose a longer tenure" if dscr < SAFE_DSCR else "Keep the surplus steady")
    profitable = int((year.revenue > year.expenses).sum())
    share = profitable / len(year)
    add("Profitable months", "pass" if share >= 0.75 else "watch" if share >= 0.5 else "fail",
        f"{profitable} of the last {len(year)} months made a profit", "Explain seasonal losses to the lender in writing")
    add("Length of records", "pass" if len(frame) >= 24 else "watch" if len(frame) >= 12 else "fail",
        f"{len(frame)} months of records supplied", "Keep at least 24 months of clean monthly records")
    if loan_projection is not None and principal > 0:
        low = float(loan_projection.closing_cash.min())
        add("Cash after repayments", "pass" if low >= max(buffer, 0) else "watch" if low >= 0 else "fail",
            f"Lowest projected cash with the loan is {low:,.0f}; your buffer is {buffer:,.0f}", "Delay spending or keep part of the loan as reserve")
    statuses = [c["status"] for c in checks]
    verdict = "Not ready yet" if "fail" in statuses else "Nearly ready" if "watch" in statuses else "Ready to apply"
    return {"verdict": verdict, "dscr": dscr, "average_surplus": surplus, "affordable_emi": capacity,
            "affordable_principal": _principal(capacity, rate, months), "rate": rate, "months": months, "checks": checks,
            "note": "Repayment arithmetic on your records. The lender makes its own decision."}


def _shift(year, month, add):
    index = year * 12 + month - 1 + add
    return index // 12, index % 12 + 1


def reminders(today, *, gst="monthly", state_group=22, tds=True, advance_tax="regular", days=60):
    """Standard due dates. The government sometimes extends them, so each item says to verify."""
    items = []

    def add(when, title, detail, kind):
        if today <= when <= today + timedelta(days=days):
            items.append({"date": when.isoformat(), "title": title, "detail": detail, "kind": kind, "days_left": (when - today).days})

    for offset in range(0, days // 28 + 2):
        year, month = _shift(today.year, today.month, offset)
        py, pm = _shift(year, month, -1)
        period = f"{calendar.month_name[pm]} {py}"
        if gst == "monthly":
            add(date(year, month, 11), "GSTR-1", f"Sales details for {period}", "GST")
            add(date(year, month, 20), "GSTR-3B and GST payment", f"Return and tax for {period}", "GST")
        elif gst == "quarterly":
            if month in (1, 4, 7, 10):
                add(date(year, month, 13), "GSTR-1 (quarterly)", f"Sales details for the quarter ending {period}", "GST")
                add(date(year, month, state_group), "GSTR-3B (quarterly)", f"Return for the quarter ending {period}", "GST")
            else:
                add(date(year, month, 25), "GST payment (PMT-06)", f"Monthly tax for {period}", "GST")
        if gst != "none" and month == 12:
            add(date(year, 12, 31), "GSTR-9 annual return", f"For FY {year - 1}-{str(year)[2:]}. Not required up to Rs 2 crore turnover", "GST")
        if tds:
            add(date(year, 4, 30) if month == 4 else date(year, month, 7), "TDS deposit", f"Tax deducted in {period}", "Income tax")
        if advance_tax == "regular" and month in (3, 6, 9, 12):
            share = {6: 15, 9: 45, 12: 75, 3: 100}[month]
            add(date(year, month, 15), "Advance tax instalment", f"At least {share}% of the year's estimated tax paid in total", "Income tax")
        elif advance_tax == "presumptive" and month == 3:
            add(date(year, 3, 15), "Advance tax (presumptive)", "Full year's tax in one instalment", "Income tax")
    return sorted(items, key=lambda i: (i["date"], i["title"]))
