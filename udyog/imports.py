"""Turn everyday exports (sales/purchase registers, bank statements, bill lists) into clean tables.

Layouts are recognised from header words, so title rows above the header are fine. Nothing is guessed
silently: every conversion returns notes about sources, skipped rows and dropped months.
"""
import csv
import io
import re

import numpy as np
import pandas as pd

from .data import money

ALIASES = {
    "date": ("invoice date", "bill date", "txn date", "transaction date", "value date", "posting date", "date"),
    "due_date": ("due on", "due date", "due by"),
    "paid_date": ("paid date", "payment date", "received on", "receipt date", "paid on"),
    "party": ("party's name", "party name", "customer name", "supplier name", "customer", "supplier", "vendor", "party", "particulars", "buyer"),
    "description": ("narration", "description", "remarks", "transaction details", "details", "particulars"),
    "invoice_id": ("invoice no", "invoice number", "invoice id", "voucher no", "vch no", "ref no", "bill no", "invoice"),
    "voucher_type": ("voucher type", "vch type"),
    "product": ("product", "stock item", "item name", "item", "service"),
    "quantity": ("quantity", "qty"),
    "cost": ("cost of goods", "cost amount", "cost"),
    "withdrawal": ("withdrawal", "debit", "paid out", "dr amount"),
    "deposit": ("deposit", "credit", "paid in", "cr amount"),
    "balance": ("closing balance", "balance"),
    "pending": ("pending amount", "outstanding amount", "pending", "outstanding"),
    "taxable": ("taxable value", "taxable amount", "net sales", "net amount"),
    "gross": ("gross total", "invoice amount", "invoice value", "bill amount", "total amount", "amount", "total", "value"),
    "tax": ("cgst", "sgst", "igst", "cess"),
    "revenue": ("revenue", "sales", "turnover", "income"),
    "expenses": ("expenses", "expense", "expenditure"),
    "category": ("category", "expense type", "head"),
    "transaction_id": ("transaction id", "txn id", "reference no", "utr", "chq", "cheque"),
}


class Unrecognised(ValueError):
    """The layout is unknown, so the owner should map the columns by hand."""


def read_grid(content, filename, max_bytes, max_rows):
    """Read every row as data; header position is decided later. CSV rows may have uneven lengths."""
    if len(content) > max_bytes:
        raise ValueError("Upload exceeds the configured file-size limit.")
    name = filename.lower()
    try:
        if name.endswith((".xlsx", ".xls")):
            grid = pd.read_excel(io.BytesIO(content), header=None, dtype=object, nrows=max_rows + 50,
                                 engine="xlrd" if name.endswith(".xls") else "openpyxl")
        else:
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = content.decode("cp1252", errors="replace")
            try:
                dialect = csv.Sniffer().sniff(text[:8000], delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            rows = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
            width = max((len(r) for r in rows), default=0)
            grid = pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object)
    except ValueError:
        raise
    except Exception:
        raise ValueError(f"{filename} could not be read. Save it as CSV or XLSX and try again.") from None
    if grid.empty:
        raise ValueError(f"{filename} has no rows.")
    if len(grid) > max_rows + 40:
        raise ValueError("Upload exceeds the configured row limit.")
    return grid.map(lambda v: "" if pd.isna(v) else v)


def _norm(value):
    return re.sub(r"\s+", " ", re.sub(r"[_\-./()₹]+", " ", str(value).lower())).strip()


def _match(header, field, taken=()):
    names = {c: _norm(c) for c in header if c not in taken}
    for alias in ALIASES[field]:
        for column, name in names.items():
            if re.search(rf"\b{re.escape(_norm(alias))}s?\b", name):
                return column
    return None


def table_from_grid(grid):
    """Find the header row: the early row with the most recognised words (at least two)."""
    words = {_norm(a) for aliases in ALIASES.values() for a in aliases}
    best, position = 1, None
    for i in range(min(40, len(grid))):
        cells = [_norm(v) for v in grid.iloc[i] if str(v).strip()]
        score = sum(any(re.search(rf"\b{re.escape(w)}s?\b", c) for w in words) for c in cells if len(c) < 40)
        if score > best:
            best, position = score, i
    if position is None:
        raise Unrecognised("No column headings were recognised in the first 40 rows.")
    title = " ".join(str(v) for i in range(position) for v in grid.iloc[i] if str(v).strip())
    names, seen = [], {}
    for j, value in enumerate(grid.iloc[position]):
        name = str(value).strip() or f"Column {j + 1}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name} {seen[name]}")
    frame = grid.iloc[position + 1:].copy()
    frame.columns = names
    frame = frame.loc[frame.astype(str).apply(lambda r: r.str.strip().ne("").any(), axis=1)]
    frame.attrs["header_row"] = position
    return frame.reset_index(drop=True), title


def dates(series):
    """ISO dates are read as ISO; every other written date is read day first (Indian order)."""
    def one(value):
        if isinstance(value, (pd.Timestamp, np.datetime64)) or hasattr(value, "year"):
            return pd.Timestamp(value)
        text = str(value).strip()
        if not text or re.fullmatch(r"\d+(\.\d+)?", text):
            return pd.NaT
        iso = re.match(r"\d{4}-\d{1,2}(-\d{1,2})?", text)
        return pd.to_datetime(iso.group(0) if iso else text, errors="coerce", dayfirst=not iso)
    parsed = pd.to_datetime(series.map(one), errors="coerce")
    return parsed.dt.tz_localize(None).dt.normalize()


def classify(frame, title=""):
    header = list(frame.columns)
    has = lambda f: _match(header, f) is not None
    low = _norm(title)
    if has("pending") and has("due_date"):
        return "outstanding"
    if has("revenue") and has("expenses") and not has("voucher_type"):
        return "monthly"
    if has("withdrawal") and has("deposit") and not has("voucher_type") and (has("balance") or has("description")):
        return "bank"
    voucher = _match(header, "voucher_type")
    kinds = " ".join(frame[voucher].astype(str).str.lower().unique()[:20]) if voucher else ""
    if re.search(r"purchase|expense", low + " " + kinds) or _match([h for h in header if "supplier" in h.lower()], "party"):
        return "purchases"
    if has("date") and (has("gross") or has("taxable") or has("deposit")) and (
            "sales" in low + kinds or has("party") or has("invoice_id")):
        return "sales"
    raise Unrecognised("This layout was not recognised as a monthly table, sales or purchase register, "
                     "bank statement or bill list.")


def _amount(frame):
    """Net-of-GST value where the file allows it."""
    header = list(frame.columns)
    column = _match(header, "taxable")
    if column:
        return frame[column].map(money).abs(), "taxable value"
    column = _match(header, "gross")
    if column:
        total = frame[column].map(money).abs()
        taxes = [c for c in header if c != column and any(t in _norm(c).split() for t in ALIASES["tax"])
                 and "rate" not in _norm(c) and "%" not in c]
        if taxes:
            return total - sum(frame[c].map(money).abs().fillna(0) for c in taxes), "total less GST"
        return total, f"'{column}'"
    parts = [frame[c].map(money).abs().fillna(0) for c in (_match(header, "withdrawal"), _match(header, "deposit")) if c]
    if not parts:
        raise ValueError("No amount column was recognised.")
    return pd.concat(parts, axis=1).max(axis=1).replace(0, np.nan), "debit/credit amount"


def register(frame):
    column = _match(list(frame.columns), "date")
    if not column:
        raise ValueError("No date column was recognised.")
    amount, basis = _amount(frame)
    out = pd.DataFrame({"date": dates(frame[column]), "amount": amount})
    voucher = _match(list(frame.columns), "voucher_type")
    if voucher:  # returns reduce the total
        out.loc[frame[voucher].astype(str).str.contains("credit note|debit note|return", case=False), "amount"] *= -1
    good = out.date.notna() & out.amount.notna()
    skipped = int((~good & out.amount.notna()).sum())
    return out[good], basis, skipped


def bank(frame):
    header = list(frame.columns)
    column = _match(header, "date")
    if not column:
        raise ValueError("No date column was recognised in the bank statement.")
    text = _match(header, "description")
    out = pd.DataFrame({
        "date": dates(frame[column]), "description": frame[text].astype(str).str.strip() if text else "",
        "withdrawal": frame[_match(header, "withdrawal")].map(money).abs().fillna(0.0),
        "deposit": frame[_match(header, "deposit")].map(money).abs().fillna(0.0)})
    balance = _match(header, "balance")
    out["balance"] = frame[balance].map(money) if balance else np.nan
    for key in ("category", "transaction_id"):
        found = _match(header, key, taken=(text,))
        out[key] = frame[found].astype(str).str.strip() if found else ""
    party = _match([h for h in header if h != text], "party")
    out["vendor"] = frame[party].astype(str).str.strip() if party else ""
    good = out.date.notna() & ((out.withdrawal > 0) | (out.deposit > 0))
    skipped = int((out.date.isna() & ((out.withdrawal > 0) | (out.deposit > 0))).sum())
    out = out[good].reset_index(drop=True)
    if len(out) > 1 and out.date.iloc[0] > out.date.iloc[-1]:  # newest first
        out = out.iloc[::-1].reset_index(drop=True)
    return out, skipped


def _monthly(frame, column="amount"):
    return frame.groupby(frame.date.dt.to_period("M"))[column].sum()


def convert(files, app):
    """files: [{filename, content}] -> monthly table plus notes. Raises ValueError with a clear reason."""
    parts, notes, kinds = {"sales": [], "purchases": [], "bank": []}, [], []
    for file in files:
        frame, title = table_from_grid(read_grid(file["content"], file["filename"],
                                                 app["max_upload_mb"] * 1024 * 1024, app["max_rows"]))
        kind = classify(frame, f"{title} {file['filename']}")
        kinds.append({"filename": file["filename"], "kind": kind})
        if kind == "monthly":
            if len(files) > 1:
                raise ValueError(f"{file['filename']} is already a monthly table. Upload it on its own.")
            return {"kind": "monthly", "files": kinds, "table": frame, "notes": [], "opening_cash": None,
                    "header_row": frame.attrs.get("header_row", 0)}
        if kind == "outstanding":
            raise ValueError(f"{file['filename']} lists unpaid bills. Open it under Customers & payments.")
        if kind == "bank":
            data, skipped = bank(frame)
            parts["bank"].append(data)
        else:
            data, basis, skipped = register(frame)
            parts[kind].append(data)
            notes.append(f"{file['filename']}: read as a {kind[:-1] if kind == 'purchases' else kind} register using {basis}.")
        if skipped:
            notes.append(f"{file['filename']}: skipped {skipped} row(s) without a readable date, such as totals.")
    if len(parts["bank"]) > 1:
        notes.append("Several bank statements were added together. Transfers between your own accounts are counted on both sides.")
    sales = _monthly(pd.concat(parts["sales"])) if parts["sales"] else None
    purchases = _monthly(pd.concat(parts["purchases"])) if parts["purchases"] else None
    statement = pd.concat(parts["bank"]) if parts["bank"] else None
    if statement is not None and statement.empty:
        statement = None
    received = _monthly(statement, "deposit") if statement is not None else None
    paid = _monthly(statement, "withdrawal") if statement is not None else None
    if statement is None and (sales is None or purchases is None):
        missing = "sales register" if sales is None else "purchase or expense register"
        raise ValueError(f"Add a {missing} or a bank statement, so both income and spending are known.")
    if sales is None:
        notes.append("Revenue is the money deposited in the bank. Loans, owner funds and transfers are included, so check them.")
    if purchases is None:
        notes.append("Expenses are the money withdrawn from the bank. Loan repayments, drawings and GST are included, so check them.")
    revenue = sales if sales is not None else received
    expenses = purchases if purchases is not None else paid
    sources = [s for s in (revenue, expenses, received) if s is not None]
    first, last = max(s.index.min() for s in sources), min(s.index.max() for s in sources)
    if first > last:
        raise ValueError("The files cover different months, so they cannot be combined.")
    if any(s.index.min() != first or s.index.max() != last for s in sources):
        notes.append(f"Only {first} to {last} is covered by every file; other months were left out.")
    index = pd.period_range(first, last, freq="M")
    out = pd.DataFrame({"date": index.strftime("%Y-%m-01"),
                        "revenue": revenue.reindex(index, fill_value=0).to_numpy(),
                        "expenses": expenses.reindex(index, fill_value=0).to_numpy()})
    empty = [str(p) for p, r, e in zip(index, out.revenue, out.expenses) if r == 0 and e == 0]
    if empty:
        notes.append("No activity was found in " + ", ".join(empty[:6]) + "; those months are zero.")
    opening = None
    if statement is not None:
        out["cash_received"] = received.reindex(index, fill_value=0).to_numpy()
        out["cash_paid"] = paid.reindex(index, fill_value=0).to_numpy()
        if len(parts["bank"]) == 1 and pd.notna(statement.balance.iloc[0]):
            head = statement.iloc[0]
            before = statement[statement.date.dt.to_period("M") < first]
            opening = round(float(head.balance - head.deposit + head.withdrawal
                                  + before.deposit.sum() - before.withdrawal.sum()), 2)
            notes.append(f"Opening cash {opening:,.0f} was worked out from the statement balance.")
    notes.append("Check that the first and last months are complete; part months distort a forecast.")
    return {"kind": "converted", "files": kinds, "table": out.round(2), "notes": notes, "opening_cash": opening}


def transactions_table(content, filename, app):
    """Bank statement or simple transaction list -> raw table and mapping for validate_transactions."""
    frame, _ = table_from_grid(read_grid(content, filename, app["max_upload_mb"] * 1024 * 1024, app["max_rows"]))
    header = list(frame.columns)
    if _match(header, "withdrawal") and _match(header, "deposit"):
        data, skipped = bank(frame)
        data["amount"] = data.deposit - data.withdrawal
        table = data[["date", "amount", "description", "vendor", "category", "transaction_id"]]
        notes = [f"Skipped {skipped} row(s) without a readable date."] if skipped else []
    else:
        amount = _match(header, "gross")
        if not amount:
            raise ValueError("No amount column, or withdrawal and deposit columns, were recognised.")
        table, taken, notes = pd.DataFrame({"amount": frame[amount]}), [amount], []
        for key, field in (("date", "date"), ("description", "description"), ("vendor", "party"),
                           ("category", "category"), ("transaction_id", "transaction_id")):
            found = _match([h for h in header if h not in taken], field)
            if key == "vendor" and "vendor" in header:
                found = "vendor"
            if found:
                table[key] = dates(frame[found]) if key == "date" else frame[found]
                taken.append(found)
    return table, {c: c for c in table.columns}, notes


def invoices_table(content, filename, app):
    """Sales invoice list or outstanding-bills list -> normalised invoices."""
    frame, _ = table_from_grid(read_grid(content, filename, app["max_upload_mb"] * 1024 * 1024, app["max_rows"]))
    header = list(frame.columns)
    party = _match(header, "party")
    dated = _match(header, "date", taken=tuple(c for c in (_match(header, "due_date"), _match(header, "paid_date")) if c))
    if not party or not dated:
        raise ValueError("Include at least an invoice date, a customer and an amount column.")
    pending = _match(header, "pending")
    amount = frame[pending].map(money).abs() if pending else _amount(frame)[0]
    out = pd.DataFrame({"date": dates(frame[dated]), "customer": frame[party].astype(str).str.strip(), "amount": amount})
    number = _match(header, "invoice_id", taken=(dated, party))
    out["invoice_id"] = frame[number].astype(str).str.strip() if number else ""
    for key in ("due_date", "paid_date"):
        found = _match(header, key)
        out[key] = dates(frame[found]) if found else pd.NaT
    product = _match(header, "product")
    out["product"] = frame[product].astype(str).str.strip() if product else ""
    cost = _match(header, "cost")
    out["cost"] = frame[cost].map(money).abs() if cost else np.nan
    good = out.date.notna() & out.amount.notna() & out.customer.ne("")
    notes = []
    if (~good & out.amount.notna()).any():
        notes.append(f"Skipped {int((~good & out.amount.notna()).sum())} row(s) without a date or customer, such as totals.")
    out = out[good].sort_values("date", kind="stable").reset_index(drop=True)
    if out.empty:
        raise ValueError("No usable invoice rows were found.")
    tracks_payment = bool(pending) or _match(header, "paid_date") is not None
    if pending:
        notes.append("This file lists only unpaid bills, so payment habits cannot be learned from it.")
    return out, {"payments": tracks_payment, "due": bool(out.due_date.notna().any()), "notes": notes}
