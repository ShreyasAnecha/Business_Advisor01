"""Explicit column mapping and strict, visible data validation."""
from dataclasses import dataclass, field
from hashlib import sha256
import io
import json
import re

import numpy as np
import pandas as pd


@dataclass
class Validation:
    data: pd.DataFrame = field(default_factory=pd.DataFrame)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors and not self.data.empty


def money(value):
    """Parse Indian/international comma-grouped numbers; reject ambiguous junk.

    Decimal separator must be a dot. Parentheses and trailing CR/DR are supported.
    Percentages are deliberately rejected instead of silently changing their units.
    """
    if pd.isna(value) or isinstance(value, (bool, np.bool_)):
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value) if np.isfinite(value) else np.nan
    text = str(value).strip()
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("() ")
    debit = bool(re.search(r"\s*DR$", text, re.I))
    text = re.sub(r"\s*(CR|DR)$", "", text, flags=re.I)
    text = re.sub(r"^(?:INR|Rs\.?|USD|EUR|GBP)\s*", "", text, flags=re.I)
    text = re.sub(r"[₹$€£,\s]", "", text)
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", text):
        return np.nan
    result = float(text)
    if not np.isfinite(result):
        return np.nan
    return -abs(result) if negative or debit else result


def read_table(content, filename, max_bytes, max_rows, sheet=0):
    if len(content) > max_bytes:
        raise ValueError("Upload exceeds the configured file-size limit.")
    if filename.lower().endswith((".xlsx", ".xls")):
        engine = "xlrd" if filename.lower().endswith(".xls") else "openpyxl"
        frame = pd.read_excel(io.BytesIO(content), sheet_name=sheet, engine=engine,
                              dtype=object, nrows=max_rows + 1)
    else:
        frame = pd.read_csv(io.BytesIO(content), dtype=object, nrows=max_rows + 1,
                            encoding="utf-8-sig", sep=None, engine="python")
    frame.columns = [str(c).strip() for c in frame.columns]
    if frame.columns.duplicated().any():
        raise ValueError("Column names must be unique.")
    if len(frame) > max_rows:
        raise ValueError("Upload exceeds the configured row limit.")
    if frame.empty:
        raise ValueError("The file has headers but no data rows.")
    return frame


def parse_dates(series, dayfirst=True):
    # Numeric dates need explicit conversion by the owner (avoids nanoseconds / Excel ambiguity).
    text = series.astype("string").str.strip()
    numeric = text.str.fullmatch(r"\d+(?:\.\d+)?", na=False)
    parsed = pd.to_datetime(text.mask(numeric), format="mixed", errors="coerce", dayfirst=dayfirst)
    try:
        if parsed.dt.tz is not None:
            parsed = parsed.dt.tz_localize(None)
    except AttributeError:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    return parsed


def validate_financials(raw, mapping, *, duplicate_policy="Reject", missing_policy="Reject",
                        invalid_policy="Reject", dayfirst=True, allow_negative=False,
                        cash_basis=False, extra_columns=()):
    result = Validation()
    required = ("date", "revenue", "expenses")
    if any(not mapping.get(k) or mapping[k] not in raw for k in required):
        result.errors.append("Map distinct date, revenue and expense columns.")
        return result
    chosen = [v for v in mapping.values() if v]
    if len(chosen) != len(set(chosen)):
        result.errors.append("Each field must use a different source column.")
        return result
    has_cash = bool(mapping.get("cash_received")) and bool(mapping.get("cash_paid"))
    has_cash_received = bool(mapping.get("cash_received"))
    has_cash_paid = bool(mapping.get("cash_paid"))
    if has_cash_received != has_cash_paid and not cash_basis:
        result.errors.append("Map both cash received and cash paid, or leave both unmapped.")
        return result
    out = pd.DataFrame({"date": parse_dates(raw[mapping["date"]], dayfirst)})
    for key in ("revenue", "expenses", "cash_received", "cash_paid"):
        if mapping.get(key):
            out[key] = raw[mapping[key]].map(money)
    for col in extra_columns:
        if col not in chosen:
            out[f"category:{col}"] = raw[col].map(money)
    invalid = out.isna().any(axis=1)
    if not allow_negative:
        invalid |= (out.drop(columns="date") < 0).any(axis=1)
    if invalid.any():
        rows = (np.flatnonzero(invalid.to_numpy()) + 2).tolist()
        message = f"{invalid.sum()} invalid row(s); spreadsheet row numbers: {rows[:15]}."
        if invalid_policy == "Reject":
            result.errors.append(message + " Correct them or explicitly exclude invalid rows.")
            return result
        result.warnings.append(message + " Excluded by your selected policy.")
        out = out.loc[~invalid].copy()
    if out.empty:
        result.errors.append("No valid financial rows remain.")
        return result
    out["date"] = out["date"].dt.to_period("M").dt.to_timestamp()
    duplicates = int(out["date"].duplicated().sum())
    if duplicates:
        if duplicate_policy == "Reject":
            result.errors.append(f"{duplicates} additional rows share a month. Choose sum only for additive records.")
            return result
        out = out.groupby("date", as_index=False).sum(numeric_only=True)
        result.warnings.append(f"Summed {duplicates} additional monthly rows. Verify these are not duplicate imports.")
    out = out.sort_values("date").set_index("date")
    full_index = pd.date_range(out.index.min(), out.index.max(), freq="MS", name="date")
    missing = full_index.difference(out.index)
    if len(missing):
        if missing_policy == "Reject":
            result.errors.append("Missing months: " + ", ".join(missing.strftime("%Y-%m")) + ". Supply data or confirm zero activity.")
            return result
        out = out.reindex(full_index, fill_value=0.0)
        result.warnings.append(f"Inserted {len(missing)} zero-activity month(s), as explicitly confirmed.")
    if cash_basis and not has_cash:
        out["cash_received"] = out["revenue"]
        out["cash_paid"] = out["expenses"]
        result.warnings.append("Cash-basis declaration: revenue and expenses are used for both cash receipts and payments; any partial cash-column mapping was ignored.")
    if len(out) < 2:
        result.errors.append("At least two distinct months are required.")
        return result
    result.data = out.reset_index()
    return result


def validate_transactions(raw, mapping, *, dayfirst=True, invalid_policy="Reject"):
    result = Validation()
    if not mapping.get("amount") or mapping["amount"] not in raw:
        result.errors.append("Map a transaction amount column.")
        return result
    chosen = [v for v in mapping.values() if v]
    if len(chosen) != len(set(chosen)):
        result.errors.append("Each transaction field must use a different column.")
        return result
    out = pd.DataFrame({"amount": raw[mapping["amount"]].map(money)})
    for key in ("description", "vendor", "category", "transaction_id"):
        out[key] = raw[mapping[key]].fillna("").astype(str).str.strip() if mapping.get(key) else ""
    if mapping.get("date"):
        out["date"] = parse_dates(raw[mapping["date"]], dayfirst)
    bad = out["amount"].isna()
    if "date" in out:
        bad |= out["date"].isna()
    if bad.any():
        message = f"{bad.sum()} transaction rows have invalid amounts or dates."
        if invalid_policy == "Reject":
            result.errors.append(message)
            return result
        result.warnings.append(message + " Excluded by your selected policy.")
        out = out.loc[~bad].copy()
    if out.empty:
        result.errors.append("No valid transactions remain.")
        return result
    identities = out.drop(columns=[], errors="ignore").astype(str).agg("|".join, axis=1)
    occurrence = identities.groupby(identities).cumcount()
    out["row_id"] = [sha256(f"{v}|{i}".encode()).hexdigest()[:24] for v, i in zip(identities, occurrence)]
    result.data = out.reset_index(drop=True)
    return result


def frame_records(frame):
    if frame is None or frame.empty:
        return []
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def from_records(records):
    frame = pd.DataFrame(records)
    if "date" in frame:
        frame["date"] = pd.to_datetime(frame["date"])
    return frame


def fingerprint(payload):
    return sha256(json.dumps(payload, sort_keys=True, default=str, allow_nan=False).encode()).hexdigest()


def safe_csv(frame):
    """Neutralize spreadsheet formula injection in exported text cells."""
    out = frame.copy()
    for col in out.select_dtypes(include=["object", "string"]).columns:
        out[col] = out[col].map(lambda x: "'" + x if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")) else x)
    return out.to_csv(index=False).encode("utf-8-sig")
