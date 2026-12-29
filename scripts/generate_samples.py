"""Generate the five synthetic businesses in sample_data/. Every name and figure is invented.

Invoices and spending are simulated first; the bank statement and the monthly table are then added up
from them, so the three files of each business agree. Run: python scripts/generate_samples.py
"""
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import random

OUT = Path(__file__).resolve().parent.parent / "sample_data"
START, MONTHS = (2023, 12), 36  # December 2023 to November 2026
END = date(2026, 11, 30)

# products: name, price, cost share, seasonal weights (Jan..Dec) or None; customers: name, share, late chance, days late, credit days
BUSINESSES = [
    dict(id="sharma_kirana", profile=dict(activity="trading", udyam=False, women_sc_st=False), name="Sharma Kirana Store", kind="Grocery shop", seed=11, opening=520000, buffer=250000, drawings=.085,
         story="Healthy shop with a festival peak every October and November.",
         show="Seasonal forecasting and a strong health score",
         base=640000, growth=0.007, season=[.94, .92, .97, .96, .98, .95, .97, 1.03, 1.05, 1.24, 1.20, 1.02], invoices=24,
         products=[("Atta and rice", 1, .80), ("Edible oil", .8, .86), ("Snacks and sweets", .7, .66), ("Household items", .5, .70)],
         customers=[("Counter sales", .60, .0, 0, 0), ("Gokul Caterers", .14, .25, 6, 15), ("Shanti Hostel", .12, .30, 8, 15), ("Rao Tea Stall", .07, .35, 9, 7), ("Sunrise School Canteen", .07, .15, 5, 15)],
         fixed=[("Shop rent", 32000, "Rent", 5), ("Staff salaries", 41000, "Salaries", 1), ("Electricity", 9500, "Utilities", 12), ("Delivery and packing", 7000, "Logistics", 18)],
         loan=None),
    dict(id="deccan_auto", profile=dict(activity="manufacturing", udyam=True, women_sc_st=False), name="Deccan Auto Components", kind="Small manufacturer", seed=23, opening=7300000, buffer=600000, drawings=.106, slowdown=1.9,
         story="Profitable on paper, but big buyers pay late and cash keeps running short.",
         show="Late-payment prediction and a cash shortfall warning",
         base=1850000, growth=0.012, season=[1.02, 1.0, 1.10, .95, .96, .95, .97, .98, 1.04, 1.03, .98, 1.02], invoices=20,
         products=[("Brake brackets", 1, .70), ("Machined shafts", .9, .66), ("Custom fixtures", .5, .52), ("Job work", .4, .81)],
         customers=[("Vertex Motors", .38, .78, 34, 45), ("Orbit Tractors", .22, .60, 24, 45), ("Kaveri Pumps", .16, .30, 10, 30), ("Prime Forge", .14, .15, 6, 30), ("Nova Gearworks", .10, .45, 16, 30)],
         fixed=[("Factory rent", 85000, "Rent", 5), ("Wages", 255000, "Salaries", 1), ("Power bill", 68000, "Utilities", 14), ("Transport", 36000, "Logistics", 20), ("Machine maintenance", 24000, "Maintenance", 22)],
         loan=dict(principal=1000000, annual_rate=13, months=36)),
    dict(id="meera_boutique", profile=dict(activity="trading", udyam=True, women_sc_st=True), name="Meera Boutique", kind="Clothing retailer", seed=37, opening=520000, buffer=200000, drawings=.075,
         story="Earns most of its profit in the wedding and festival months and loses money in summer.",
         show="Loss-making months and planning for the off season",
         base=430000, growth=0.004, season=[1.12, 1.18, .82, .78, .85, .58, .56, .80, .98, 1.55, 1.70, 1.42], invoices=26,
         products=[("Bridal wear", 1, .54), ("Sarees", .9, .62), ("Kurtis", .7, .58), ("Accessories", .35, .45), ("Tailoring", .3, .74)],
         customers=[("Walk-in customers", .68, .0, 0, 0), ("Utsav Event Planners", .14, .45, 14, 30), ("Riya Resellers", .11, .55, 18, 21), ("Anand Uniforms", .07, .20, 7, 30)],
         fixed=[("Showroom rent", 62000, "Rent", 5), ("Staff salaries", 58000, "Salaries", 1), ("Electricity", 11000, "Utilities", 12), ("Advertising", 14000, "Marketing", 16)],
         loan=None),
    dict(id="annapurna_foods", profile=dict(activity="services", udyam=False, women_sc_st=True), name="Annapurna Foods", kind="Catering kitchen", seed=41, opening=1650000, buffer=300000, drawings=.02,
         story="Sales are flat while ingredient costs climb, so the margin is slowly disappearing.",
         show="Falling margins, a weak health score and a loan that is not affordable",
         base=920000, growth=-0.001, season=[1.04, 1.05, .98, .97, 1.02, .93, .92, .95, 1.0, 1.05, 1.08, 1.10], invoices=22,
         products=[("Office lunch contracts", 1, .60), ("Event catering", .9, .56), ("Tiffin service", .6, .68), ("Snack boxes", .4, .63)], cost_drift=0.0062,
         customers=[("Zenith Software Park", .34, .35, 12, 30), ("City Marriage Hall", .22, .40, 12, 15), ("Tiffin subscribers", .20, .0, 0, 0), ("Lakeview Clinic", .13, .20, 6, 30), ("Metro Coaching Classes", .11, .50, 18, 30)],
         fixed=[("Kitchen rent", 58000, "Rent", 5), ("Cook and helper wages", 142000, "Salaries", 1), ("Gas and electricity", 41000, "Utilities", 11), ("Delivery fuel", 22000, "Logistics", 19)],
         loan=dict(principal=800000, annual_rate=14, months=24)),
    dict(id="techfix_services", profile=dict(activity="services", udyam=True, women_sc_st=False), name="TechFix IT Services", kind="IT support firm", seed=53, opening=900000, buffer=300000, drawings=.17,
         story="Growing quickly on service contracts and thinking about a loan to expand.",
         show="Growth forecasting and a loan check that passes",
         base=520000, growth=0.021, season=[1.0, .99, 1.08, .97, .98, 1.0, 1.0, .99, 1.02, .98, .97, 1.02], invoices=18,
         products=[("Annual support contracts", 1, .30), ("Network installation", .8, .58), ("Laptop repair", .4, .42), ("Cloud backup", .5, .35)],
         customers=[("Greenfield Schools", .26, .20, 8, 30), ("Medicare Labs", .22, .25, 9, 30), ("Skyline Realty", .20, .55, 19, 30), ("Harbor Logistics", .18, .35, 12, 30), ("Walk-in repairs", .14, .0, 0, 0)],
         fixed=[("Office rent", 38000, "Rent", 5), ("Engineer salaries", 148000, "Salaries", 1), ("Internet and software", 17000, "Utilities", 9), ("Travel", 13000, "Logistics", 21)], fixed_growth=0.012,
         loan=dict(principal=600000, annual_rate=12, months=36)),
]


def month_at(i):
    index = START[0] * 12 + START[1] - 1 + i
    return index // 12, index % 12 + 1


def month_days(y, m):
    return ((date(y + m // 12, m % 12 + 1, 1)) - date(y, m, 1)).days


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def build(b):
    rng = random.Random(b["seed"])
    invoices, entries, revenue, expenses, number = [], [], [0.0] * MONTHS, [0.0] * MONTHS, 1000
    names = [c[0] for c in b["customers"]]
    for i in range(MONTHS):
        y, m = month_at(i)
        days = month_days(y, m)
        target = b["base"] * (1 + b["growth"]) ** i * b["season"][m - 1] * rng.uniform(.97, 1.03)
        picks = [(c, rng.choices(b["products"], [p[1] for p in b["products"]])[0]) for c in b["customers"]]
        while len(picks) < b["invoices"]:
            c = rng.choices(b["customers"], [c[1] for c in b["customers"]])[0]
            picks.append((c, rng.choices(b["products"], [p[1] for p in b["products"]])[0]))
        counts = {n: sum(p[0][0] == n for p in picks) for n in names}
        weights = [c[1] / counts[c[0]] * rng.uniform(.6, 1.4) for c, _ in picks]
        cost_total = 0.0
        for (c, product), w, day in zip(picks, weights, sorted(rng.randint(1, days) for _ in picks)):
            amount = round(target * w / sum(weights) / 10) * 10
            cost = round(amount * min(.97, product[2] * (1 + b.get("cost_drift", 0)) ** i * rng.uniform(.96, 1.04)))
            made = date(y, m, day)
            due = made + timedelta(days=c[4])
            if c[4] == 0:
                paid = made
            else:  # larger bills are a little more likely to be late
                slow = b.get("slowdown", 0) * max(0, i - 20) / (MONTHS - 20)  # big buyers can start paying later
                late = rng.random() < min(.95, c[2] * (1 + slow / 4) * (1.25 if w > c[1] / counts[c[0]] else .75))
                paid = due + timedelta(days=max(1, round(rng.gauss(c[3] * (1 + slow), c[3] / 3)))) if late else due - timedelta(days=rng.randint(0, min(8, c[4])))
            number += 1
            settled = paid if paid <= END else None
            invoices.append([f"INV-{number}", made, c[0], product[0], amount, cost, due, settled or ""])
            revenue[i] += amount
            cost_total += cost
            if settled:
                entries.append([settled, f"Receipt INV-{number}", c[0], "Customer receipt", 0, amount])
        # Materials are billed this month and paid in two parts to suppliers.
        expenses[i] += cost_total
        for part, day in ((.55, 10), (.45, 25)):
            entries.append([date(y, m, day), "Material purchase", rng.choice(["Mahalaxmi Traders", "Bharat Supplies"]), "Materials", round(cost_total * part), 0])
        for label, amount, category, day in b["fixed"]:
            value = round(amount * (1 + b.get("fixed_growth", .003)) ** i * rng.uniform(.98, 1.02))
            expenses[i] += value
            entries.append([date(y, m, day), label, label, category, value, 0])
        # Owner drawings and income tax leave the bank but are not business expenses.
        entries.append([date(y, m, 28), "Owner drawings and tax", "Proprietor", "Drawings", round(target * b["drawings"] / 100) * 100, 0])
    # Things the transaction check should find: a double payment, two odd payments and one odd vendor.
    odd = [MONTHS - 2, MONTHS - 5, MONTHS - 9]
    y, m = month_at(odd[0])
    twin = [date(y, m, 25), "Material purchase bill 7781", "Bharat Supplies", "Materials", round(b["base"] * .06), 0]
    y, m = month_at(odd[1])
    large = [date(y, m, 27), "Urgent advance", "Quick Deal Agency", "Miscellaneous", round(b["base"] * .22), 0]
    y, m = month_at(odd[2])
    cash = [date(y, m, 26), "Cash withdrawal", "Self", "Miscellaneous", round(b["base"] * .09), 0]
    entries += [twin, list(twin), large, cash]
    for index, value in ((odd[0], twin[4] * 2), (odd[1], large[4]), (odd[2], cash[4])):
        expenses[index] += value
    entries.sort(key=lambda e: (e[0], e[1]))
    balance, received, paid_out, rows = b["opening"], [0] * MONTHS, [0] * MONTHS, []
    for k, (when, text, vendor, category, out, into) in enumerate(entries):
        balance += into - out
        i = (when.year - START[0]) * 12 + when.month - START[1]
        received[i] += into
        paid_out[i] += out
        rows.append([when, text, vendor, category, f"TXN{b['seed']}{k:05d}", out or "", into or "", balance])
    folder = OUT / b["id"]
    write(folder / "invoices.csv", ["invoice_no", "invoice_date", "customer", "product", "amount", "cost", "due_date", "paid_date"], invoices)
    write(folder / "bank_statement.csv", ["date", "description", "vendor", "category", "transaction_id", "withdrawal", "deposit", "balance"], rows)
    write(folder / "monthly_financials.csv", ["month", "revenue", "expenses", "cash_received", "cash_paid"],
          [[f"{y}-{m:02d}-01", round(revenue[i]), round(expenses[i]), received[i], paid_out[i]] for i, (y, m) in ((i, month_at(i)) for i in range(MONTHS))])
    print(f"{b['name']:26} revenue {sum(revenue):>12,.0f} profit {sum(revenue) - sum(expenses):>11,.0f} "
          f"cash {b['opening']:>9,} -> {balance:>11,} low {min(r[-1] for r in rows):>11,}")
    return {"id": b["id"], "name": b["name"], "kind": b["kind"], "story": b["story"], "shows": b["show"],
            "options": {"opening_cash": b["opening"], "buffer": b["buffer"], **({"loan": {**b["loan"], "upfront_spend": b["loan"]["principal"]}} if b["loan"] else {})},
            "profile": b["profile"]}


def everyday_files():
    """Tally-style files for showing the import step: title rows, GST columns, a total row and Indian dates."""
    folder = OUT / "everyday_files"
    with (OUT / "sharma_kirana" / "invoices.csv").open(encoding="utf-8") as handle:
        source = [r for r in csv.DictReader(handle) if r["invoice_date"] >= "2025-04-01"]
    pretty = lambda text: date.fromisoformat(text).strftime("%d-%b-%y").lstrip("0")
    sales, buys = [], []
    for r in source:
        net, cost = int(r["amount"]), int(r["cost"])
        sales.append([pretty(r["invoice_date"]), r["customer"], "Sales", r["invoice_no"], net, round(net * .025, 2), round(net * .025, 2), round(net * 1.05, 2)])
        buys.append([pretty(r["invoice_date"]), "Mahalaxmi Traders", "Purchase", r["invoice_no"].replace("INV", "PUR"), cost, round(cost * .025, 2), round(cost * .025, 2), round(cost * 1.05, 2)])
    for name, title, rows in (("tally_sales_register.csv", "Sales Register", sales), ("tally_purchase_register.csv", "Purchase Register", buys)):
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerows([["Sharma Kirana Store (synthetic sample)"], [title], ["1-Apr-25 to 30-Nov-26"],
                              ["Date", "Particulars", "Voucher Type", "Voucher No.", "Taxable Value", "CGST", "SGST", "Gross Total"], *rows,
                              ["", "Grand Total", "", "", *[round(sum(r[k] for r in rows), 2) for k in range(4, 8)]]])


if __name__ == "__main__":
    listing = [build(b) for b in BUSINESSES]
    (OUT / "catalogue.json").write_text(json.dumps(listing, indent=2) + "\n", encoding="utf-8")
    everyday_files()
