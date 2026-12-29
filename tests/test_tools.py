import base64
from datetime import date
import io

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from udyog import advice, customers, imports, samples
from udyog.api import create_app
from udyog.forecast_cache import cached_forecast
from udyog.forecasting import forecast_series
from udyog.storage import Store

APP = {"max_upload_mb": 20, "max_rows": 100000}


@pytest.fixture
def client(tmp_path, config):
    store = Store(tmp_path / "tools.sqlite", {**config["security"], "pbkdf2_iterations": 1000})
    client = TestClient(create_app(store))
    assert client.post("/api/auth/demo").status_code == 201
    return client


def file(text, name="file.csv"):
    return {"filename": name, "content": text.encode()}


SALES = """My Shop
Sales Register
Date,Particulars,Voucher Type,Voucher No.,Taxable Value,CGST,SGST,Gross Total
1-Apr-26,Asha,Sales,1,"1,000",25,25,"1,050"
3-May-26,Ravi,Sales,2,2000,50,50,2100
4-May-26,Ravi,Credit Note,3,200,5,5,210
,Grand Total,,,3200,80,80,3360
"""
PURCHASE = SALES.replace("Sales", "Purchase").replace("Credit Note", "Purchase").replace("1,000", "600").replace("2000", "900")
BANK = """Date,Narration,Withdrawal Amt.,Deposit Amt.,Closing Balance
02/04/2026,UPI Asha,,1050,6050
05/04/2026,Rent,500,,5550
12/05/2026,NEFT Ravi,,2100,7650
"""


def test_registers_become_a_net_of_gst_monthly_table():
    out = imports.convert([file(SALES, "sales.csv"), file(PURCHASE, "purchase.csv")], APP)
    table = out["table"]
    assert table.date.tolist() == ["2026-04-01", "2026-05-01"]
    assert table.revenue.tolist() == [1000, 1800]  # the credit note is taken off, the total row ignored
    assert table.expenses.tolist() == [600, 1100]
    assert any("skipped 1 row" in n for n in out["notes"])


@pytest.mark.parametrize("newest_first", [False, True])
def test_bank_statement_uses_indian_dates_and_finds_opening_cash(newest_first):
    head, *rows = BANK.strip().split("\n")
    out = imports.convert([file("\n".join([head, *(rows[::-1] if newest_first else rows)]))], APP)
    assert out["table"].cash_received.tolist() == [1050, 2100]
    assert out["table"].cash_paid.tolist() == [500, 0]
    assert out["opening_cash"] == 5000


def test_import_errors_say_what_is_missing():
    with pytest.raises(ValueError, match="purchase or expense register"):
        imports.convert([file(SALES, "sales.csv")], APP)
    with pytest.raises(imports.Unrecognised):
        imports.convert([file("a,b\n1,2\n")], APP)


def test_excel_register_with_title_rows():
    buffer = io.BytesIO()
    rows = [["Shop", None, None], [None, None, None], ["Date", "Party Name", "Invoice Amount"], [pd.Timestamp("2026-04-01"), "Asha", 500]]
    pd.DataFrame(rows).to_excel(buffer, index=False, header=False)
    invoices, _ = imports.invoices_table(buffer.getvalue(), "x.xlsx", APP)
    assert invoices.date.tolist() == [pd.Timestamp("2026-04-01")] and invoices.amount.tolist() == [500]


@pytest.mark.parametrize("item", samples.catalogue(), ids=lambda s: s["id"])
def test_sample_files_agree_with_each_other(item):
    files = samples.load(item["id"])["files"]
    read = lambda k: pd.read_csv(io.BytesIO(base64.b64decode(files[k]["content_b64"])))
    monthly, invoices, bank = read("financials"), read("invoices"), read("transactions")
    assert len(monthly) == 36 and monthly.month.iloc[-1] == "2026-11-01"
    assert invoices.amount.sum() == monthly.revenue.sum()
    assert bank.deposit.sum() == monthly.cash_received.sum() and bank.withdrawal.sum() == monthly.cash_paid.sum()
    converted = imports.convert([{"filename": "b.csv", "content": base64.b64decode(files["transactions"]["content_b64"])}], APP)
    assert converted["opening_cash"] == item["options"]["opening_cash"]
    assert converted["table"].cash_received.sum() == monthly.cash_received.sum()


def invoices(rows):
    frame = pd.DataFrame(rows, columns=["invoice_id", "date", "customer", "amount", "due_date", "paid_date"])
    for c in ("date", "due_date", "paid_date"):
        frame[c] = pd.to_datetime(frame[c])
    return frame.assign(product="", cost=float("nan"))


def test_late_payment_features_never_use_the_future():
    base = [("1", "2026-01-01", "A", 100, "2026-01-31", "2026-03-15"), ("2", "2026-02-05", "A", 100, "2026-03-07", "2026-03-01"),
            ("3", "2026-04-01", "A", 100, "2026-05-01", None)]
    as_of = pd.Timestamp("2026-04-02")
    before = customers._features(customers._with_outcomes(invoices(base), as_of))
    changed = [base[0], (*base[1][:5], "2026-04-02"), base[2]]  # invoice 2 now paid late, on the last day
    after = customers._features(customers._with_outcomes(invoices(changed), as_of))
    pd.testing.assert_frame_equal(before.iloc[:2], after.iloc[:2])
    assert before.past_invoices.iloc[0] == 0
    # On 5 February the first bill was already overdue but its final delay was not yet known.
    assert before.past_invoices.iloc[1] > 0 and before.past_days_late.iloc[1] == 0


def test_small_history_falls_back_and_says_so():
    out = customers.late_payments(invoices([("1", "2026-01-01", "A", 100, "2026-01-31", None)]), pd.Timestamp("2026-02-10"))
    assert out["evaluation"] is None and out["open"][0]["days_overdue"] == 10 and out["notes"]


def test_partial_costs_never_show_a_profit():
    frame = invoices([("1", "2026-01-01", "A", 100, None, None), ("2", "2026-01-02", "A", 100, None, None)])
    frame["cost"] = [60, float("nan")]
    assert customers.profitability(frame, "customer")[0]["profit"] is None


def test_health_and_loan_checks(financials):
    health = advice.health_score(financials, current_cash=1e9)
    assert 0 <= health["score"] <= 100 and {c["name"] for c in health["checks"]} >= {"Cash reserve", "Collections"}
    surplus = float((financials.revenue - financials.expenses).tail(12).mean())
    good = advice.loan_readiness(financials, {"principal": surplus, "annual_rate": 12, "months": 12})
    assert good["verdict"] == "Ready to apply" and good["dscr"] > 1.25
    bad = advice.loan_readiness(financials.assign(expenses=financials.revenue * 2), {"principal": 1000, "annual_rate": 12, "months": 12})
    assert bad["verdict"] == "Not ready yet" and bad["affordable_emi"] == 0


def test_reminder_dates():
    find = lambda items: {(i["title"], i["date"]) for i in items}
    monthly = find(advice.reminders(date(2026, 12, 29)))
    assert {("GSTR-9 annual return", "2026-12-31"), ("GSTR-1", "2027-01-11"), ("GSTR-3B and GST payment", "2027-01-20"), ("TDS deposit", "2027-01-07")} <= monthly
    quarterly = find(advice.reminders(date(2026, 12, 29), gst="quarterly", state_group=24, tds=False))
    assert {("GSTR-1 (quarterly)", "2027-01-13"), ("GSTR-3B (quarterly)", "2027-01-24"), ("GST payment (PMT-06)", "2027-02-25")} <= quarterly
    assert ("TDS deposit", "2027-04-30") in find(advice.reminders(date(2027, 4, 1)))


def test_cache_returns_the_same_forecast(financials, config):
    args = (financials.date, financials.revenue, config["forecast"], True)
    direct, first, again = forecast_series(*args), cached_forecast(*args), cached_forecast(*args)
    pd.testing.assert_frame_equal(direct.forecast, first.forecast)
    pd.testing.assert_frame_equal(first.forecast, again.forecast)
    again.forecast["prediction"] = 0  # a caller cannot damage the stored copy
    assert cached_forecast(*args).forecast.prediction.sum() > 0


def test_demo_accounts_are_separate_and_have_no_password(client):
    names = {b["name"] for b in client.get("/api/businesses").json()["businesses"]}
    assert names == {s["name"] for s in samples.catalogue()}
    me = client.get("/api/auth/me").json()["user"]["username"]
    other = TestClient(client.app)
    for password in ("", "!demo", "x"):
        assert other.post("/api/auth/login", json={"username": me, "password": password}).status_code in (401, 422)
    other.post("/api/auth/demo")
    assert other.get("/api/auth/me").json()["user"]["username"] != me


def test_old_demo_accounts_are_removed_but_real_ones_stay(tmp_path, config):
    store = Store(tmp_path / "d.sqlite", {**config["security"], "pbkdf2_iterations": 1000})
    real = store.register("owner", "long-password-1")
    store.create_business(real, "Shop")
    for _ in range(4):
        user = store.create_demo(["A"], keep=2)
        store.save_run(user["id"], store.businesses(user["id"])[0]["id"], "r", "d", {}, {})
    with store.connection() as db:
        assert db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 3
    assert store.businesses(real)


def test_tool_routes(client):
    sample = client.get("/api/samples/deccan_auto").json()
    files = sample["files"]
    assert client.get("/api/samples/..%2F..%2Fconfig").status_code in (400, 404)
    business = client.get("/api/businesses").json()["businesses"][0]["id"]
    screened = client.post(f"/api/businesses/{business}/transactions", json=files["transactions"]).json()
    assert any(r["vendor"] == "Quick Deal Agency" for r in screened["rows"])
    twin = [r for r in screened["rows"] if r["possible_duplicate"]]
    assert len(twin) == 2
    client.put(f"/api/businesses/{business}/reviews", json={"reviews": [{"row_id": twin[0]["row_id"], "decision": "Confirmed anomaly"}]})
    again = client.post(f"/api/businesses/{business}/transactions", json=files["transactions"]).json()
    assert next(r for r in again["rows"] if r["row_id"] == twin[0]["row_id"])["decision"] == "Confirmed anomaly"
    assert client.post("/api/businesses/99999/transactions", json=files["transactions"]).status_code == 404
    mapping = client.post("/api/analysis/preview", json=files["financials"]).json()["suggested_mapping"]
    pdf = client.post("/api/tools/report", json={**files["financials"], "mapping": mapping, "options": sample["options"], "business": "Deccan"})
    assert pdf.content[:4] == b"%PDF"
    assert client.post("/api/tools/convert", json={"files": [{"filename": "x.csv", "content_b64": base64.b64encode(b"a,b\n1,2").decode()}]}).json() == {"kind": "unknown"}
    assert client.post("/api/tools/invoice", json={"filename": "x.exe", "content_b64": "aGk="}).status_code == 400
    assert client.post("/api/tools/invoice", json={"filename": "x.pdf", "content_b64": "aGk="}).status_code == 400
    assert TestClient(client.app).get("/api/samples").status_code == 401
