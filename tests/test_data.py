import io
import numpy as np
import pandas as pd
import pytest

from udyog.data import money, validate_financials, validate_transactions, read_table, safe_csv, fingerprint


@pytest.mark.parametrize("value,expected", [("₹1,25,000.50", 125000.5), ("(Rs. 2,500)", -2500),
    ("123.45 DR", -123.45), ("123 CR", 123), ("USD 12.50", 12.5), (0, 0)])
def test_currency_parser(value, expected):
    assert money(value) == expected


@pytest.mark.parametrize("value", ["10%", "not paid", float("inf"), "", True])
def test_currency_parser_rejects_bad_values(value):
    assert np.isnan(money(value))


def raw():
    return pd.DataFrame({"Month": ["2025-02-01", "2025-01-01"], "Sales": ["₹2,000", "1,000"], "Costs": ["500", "400"]})


MAPPING = {"date": "Month", "revenue": "Sales", "expenses": "Costs"}


def test_sort_dates_and_explicit_cash_basis():
    result = validate_financials(raw(), MAPPING)
    assert result.ok
    assert list(result.data.revenue) == [1000, 2000]
    assert "cash_received" not in result.data
    cash = validate_financials(raw(), MAPPING, cash_basis=True)
    assert cash.ok
    assert cash.data.cash_received.equals(cash.data.revenue)


def test_duplicate_month_policy_is_explicit():
    frame = pd.concat([raw(), raw().iloc[:1]], ignore_index=True)
    assert not validate_financials(frame, MAPPING).ok
    result = validate_financials(frame, MAPPING, duplicate_policy="Sum additive rows")
    assert result.ok and result.data.revenue.iloc[-1] == 4000


def test_missing_months_not_silently_interpolated():
    frame = raw()
    frame.loc[0, "Month"] = "2025-03-01"
    assert not validate_financials(frame, MAPPING).ok
    result = validate_financials(frame, MAPPING, missing_policy="Confirm zero activity")
    assert result.ok and len(result.data) == 3 and result.data.revenue.iloc[1] == 0


def test_invalid_mapping_and_missing_amounts_block_analysis():
    assert not validate_financials(raw(), {**MAPPING, "expenses": "Sales"}).ok
    frame = raw()
    frame.loc[0, "Sales"] = "unknown"
    assert not validate_financials(frame, MAPPING).ok


def test_transactions_keep_negative_amounts_and_stable_ids():
    frame = pd.DataFrame({"a": ["100 DR", "100 CR"], "d": ["2025-01-01", "2025-01-02"]})
    result = validate_transactions(frame, {"amount": "a", "date": "d"})
    assert result.ok and result.data.amount.tolist() == [-100, 100]
    assert result.data.row_id.nunique() == 2
    assert result.data.row_id.tolist() == validate_transactions(frame, {"amount": "a", "date": "d"}).data.row_id.tolist()


def test_csv_limits_excel_and_formula_export():
    content = b"month,sales,expenses\n2025-01,100,90\n2025-02,200,95\n"
    assert len(read_table(content, "data.csv", 1000, 10)) == 2
    with pytest.raises(ValueError):
        read_table(content, "data.csv", 10, 10)
    with pytest.raises(ValueError):
        read_table(content, "data.csv", 1000, 1)
    buf = io.BytesIO()
    raw().to_excel(buf, index=False)
    assert len(read_table(buf.getvalue(), "data.xlsx", 100000, 10)) == 2
    text = safe_csv(pd.DataFrame({"memo": ["=HYPERLINK(x)", "normal"]})).decode("utf-8-sig")
    assert "'=HYPERLINK" in text


def test_fingerprint_changes_with_assumptions():
    assert fingerprint({"loan": 100}) != fingerprint({"loan": 200})
