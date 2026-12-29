"""Match a business to Indian central government schemes with fixed, visible rules.

The matching uses the monthly figures the owner uploaded plus a few answers the figures cannot give.
A match means "worth checking", never "eligible": the bank or department decides. Limits and open or
closed status change, so review SCHEMES, SIZE_LIMITS and CHECKED_ON together against the linked pages.
"""
from .advice import SAFE_DSCR, loan_readiness
from .ai import money

CHECKED_ON = "2026-12-29"
LAKH, CRORE = 100_000, 10_000_000
# Turnover side of the MSME definition in force since 1 April 2025. Investment limits apply as well.
SIZE_LIMITS = (("Micro", 10 * CRORE), ("Small", 100 * CRORE), ("Medium", 500 * CRORE))
ACTIVITIES = ("manufacturing", "food_processing", "services", "trading", "artisan")
LATE_COLLECTION = 95  # per cent of sales collected; below this, slow payers are worth acting on

SCHEMES = {
    "udyam": ("Udyam registration", "Free government registration for small businesses. Most other schemes ask for it.",
              "https://udyamregistration.gov.in/"),
    "mudra": ("Pradhan Mantri Mudra Yojana", "Business loans up to Rs 20 lakh from banks, without collateral.",
              "https://www.mudra.org.in/"),
    "cgtmse": ("CGTMSE credit guarantee", "The government guarantees part of a bank loan of up to Rs 10 crore, so the bank can lend with little or no collateral.",
               "https://www.cgtmse.in/"),
    "standup": ("Stand-Up India", "Bank loans above Rs 10 lakh and up to Rs 1 crore for a first new venture. Open until 31 March 2031.",
                "https://www.standupmitra.in/"),
    "vishwakarma": ("PM Vishwakarma", "Training, up to Rs 15,000 for tools, and loans of Rs 1 lakh then Rs 2 lakh at 5% interest.",
                    "https://pmvishwakarma.gov.in/"),
    "treds": ("TReDS invoice discounting", "Sell unpaid invoices on an RBI-regulated platform and get the money early.",
              "https://www.rbi.org.in/Scripts/FAQView.aspx?Id=132"),
    "delayed": ("Delayed payment protection", "By law, buyers must pay micro and small suppliers within the agreed time and never later than 45 days, or owe interest.",
                "https://odr.msme.gov.in/"),
    "pmegp": ("PMEGP subsidy", "A subsidy of 15% to 35% on the cost of setting up a new unit.", "https://pmegp.msme.gov.in/"),
    "pmfme": ("PMFME food processing subsidy", "A 35% subsidy, up to Rs 10 lakh, for micro food processing units.", "https://pmfme.mofpi.gov.in/"),
}
ORDER = {"may_fit": 0, "check": 1, "closed": 2, "no": 3}


def business_size(turnover):
    return next((name for name, limit in SIZE_LIMITS if turnover <= limit), "Above the MSME limits")


def suggest(data, profile):
    """data: the object from ai.read_analysis. profile: the owner's answers (see api_tools.SchemeProfile)."""
    frame, rs = data.frame, lambda v: money(v, "Rs")
    year = frame.tail(12)
    turnover = float(year.revenue.mean() * 12)
    size = business_size(turnover)
    small = size in ("Micro", "Small")
    need, activity = float(profile.get("need") or 0), profile["activity"]
    registered, new_venture = profile["udyam"], profile["new_venture"]
    trader = activity == "trading"
    readiness = loan_readiness(frame, {"principal": need, "annual_rate": profile.get("annual_rate") or 12,
                                       "months": profile.get("months") or 36})
    capacity, dscr = readiness["affordable_principal"], readiness["dscr"]
    amount = need or capacity

    collected = None
    # Identical columns mean the owner keeps cash-basis books, which say nothing about collections.
    if "cash_received" in frame and year.revenue.sum() > 0 and not year.cash_received.equals(year.revenue):
        collected = float(year.cash_received.sum() / year.revenue.sum() * 100)
    baseline = data.cash.get("Baseline")
    low = None if baseline is None else float(baseline.closing_cash.min())
    short = low is not None and low < max(data.buffer, 0)

    if need:
        asked = f"You are looking for {rs(need)}"
    else:
        asked = f"Your average surplus could support a loan of about {rs(capacity)}"
    terms = f"at {readiness['rate']:g}% for {readiness['months']} months"
    if dscr is None:
        repay = None
    elif dscr >= SAFE_DSCR:
        repay = f"Your average monthly surplus is {dscr:.1f} times the EMI {terms}"
    elif readiness["average_surplus"] <= 0:
        repay = "Take care: your records show no monthly surplus, so improve profit before taking a loan"
    else:
        repay = (f"Take care: your average monthly surplus of {rs(readiness['average_surplus'])} does not comfortably cover the EMI "
                 f"{terms}, so a smaller loan is safer")
    affordable = dscr is None or dscr >= SAFE_DSCR
    items = []

    def add(key, status, why, confirm=()):
        name, benefit, link = SCHEMES[key]
        items.append({"id": key, "name": name, "benefit": benefit, "link": link, "status": status,
                      "why": [w for w in why if w], "confirm": list(confirm)})

    def loan(key, fits, why, confirm):
        """A borrowing scheme: never a clean match when the records cannot carry the repayment."""
        add(key, "may_fit" if fits and affordable else "check", [*why, repay], confirm)

    turnover_text = f"Yearly sales of about {rs(turnover)} are in the {size.lower()} range"
    if registered:
        pass
    elif size == "Above the MSME limits":
        add("udyam", "no", [f"Yearly sales of about {rs(turnover)} are above the Rs 500 crore limit"])
    else:
        add("udyam", "may_fit", [turnover_text, "You said you are not registered yet"],
            ["Your investment in machinery and equipment is within the limit too", "You have an Aadhaar and PAN"])

    no_loan = "Your records show no monthly surplus to repay a loan from, so improve profit before borrowing"
    if not small:
        for key in ("mudra", "cgtmse"):
            add(key, "no", ["This is for micro and small businesses"])
    elif not amount:
        for key in ("mudra", "cgtmse"):
            add(key, "no", [no_loan])
    else:
        if need > 20 * LAKH:
            add("mudra", "no", [f"{asked}, above the Rs 20 lakh limit"])
        else:
            category = ("Shishu, up to Rs 50,000" if need <= 50_000 else "Kishore, Rs 50,000 to Rs 5 lakh" if need <= 5 * LAKH
                        else "Tarun, Rs 5 lakh to Rs 10 lakh" if need <= 10 * LAKH else "Tarun Plus, Rs 10 lakh to Rs 20 lakh")
            confirm = ["The business is not a registered company, and is not crop farming"]
            if need > 10 * LAKH:
                confirm.insert(0, "You have already taken and repaid a Tarun loan. Without that, the limit is Rs 10 lakh")
            loan("mudra", need <= 10 * LAKH, [asked, f"Matching category: {category}" if need else "Enter an amount to see your category"], confirm)
        if need > 10 * CRORE:
            add("cgtmse", "no", [f"{asked}, above the Rs 10 crore limit"])
        else:
            loan("cgtmse", registered, [asked, turnover_text, None if registered else "You need Udyam registration first"],
                 ["Your bank is a CGTMSE member and agrees to use the guarantee", "You can pay the yearly guarantee fee if the bank passes it on"])

    if not new_venture:
        add("standup", "no", ["This is only for starting a first new venture, not for a running business"])
    elif not profile["women_sc_st"]:
        add("standup", "no", ["This is only for women, SC and ST entrepreneurs"])
    elif need and not 10 * LAKH < need <= CRORE:
        add("standup", "no", [f"{asked}, outside the Rs 10 lakh to Rs 1 crore range"])
    else:
        loan("standup", need > 0, ["You are starting a new venture with a woman, SC or ST owner", asked if need else "Enter how much you need to check the loan range"],
             ["It is your first venture in this field", "The woman, SC or ST owner holds at least 51%", "You can bring about 15% of the project cost"])

    if activity == "artisan":
        loan("vishwakarma", False, ["You work by hand in a traditional trade",
                                   f"{asked}, but the scheme lends Rs 3 lakh in total" if need > 3 * LAKH else None,
                                    "The official site says its 30 lakh registration target was reached in September 2025, so ask a Common Service Centre if new registrations are open"],
             ["Your trade is one of the 18 on the official list", "You are 18 or older and nobody else in your family has registered",
              "No PMEGP, Mudra or PM SVANidhi loan in the past 5 years", "Nobody in the family is in government service"])
    else:
        add("vishwakarma", "no", ["This is only for artisans in 18 traditional trades"])

    slow = [f"Only {collected:.0f}% of the last {len(year)} months' sales has been collected" if collected is not None and collected < LATE_COLLECTION else None,
            f"Your cash is projected to fall to {rs(low)}, below your buffer" if short else None]
    # A cash gap alone can come from losses, so only slow collection counts as a late-payment problem.
    late, unknown = slow[0] is not None, collected is None
    for key in ("treds", "delayed"):
        if trader:
            add(key, "no", ["Government rules limit shops and traders to bank lending benefits, so this may not cover you"])
        elif not small and (key == "delayed" or size != "Medium"):
            add(key, "no", ["This is for micro and small suppliers" if key == "delayed" else "This is for registered small and medium businesses"])
        elif not late and not unknown:
            add(key, "no", ["Your figures show no problem collecting money from customers right now"])
        else:
            why = slow if late else ["Add cash received and cash paid to your records to see if slow payments affect you"]
            confirm = (["Your buyers are companies or government bodies that use a TReDS platform", "The buyer accepts the invoice on the platform"]
                       if key == "treds" else ["The late invoices are for goods or services sold after you registered on Udyam",
                                               "The buyer has accepted the goods or services. With no written agreement, payment is due within 15 days"])
            add(key, "may_fit" if registered and late else "check",
                [*why, None if registered else "You need Udyam registration first"], confirm)

    add("pmegp", "closed", ["The official portal says new applications are not being accepted until the scheme is renewed",
                            "Look again when it reopens" if new_venture else "It is mainly for new units, not for a running business"])
    if activity == "food_processing":
        add("pmfme", "closed", ["Its approved period ended on 30 September 2026 and we found no renewal. Ask your District Resource Person before spending money"])

    return {"checked_on": CHECKED_ON, "items": sorted(items, key=lambda i: ORDER[i["status"]]),
            "figures": {"turnover": turnover, "estimated": len(year) < 12, "size": size, "average_surplus": readiness["average_surplus"],
                        "affordable_principal": capacity, "collected": collected},
            "note": "These are suggestions from fixed rules, not approval. Central schemes only; your state may offer more. "
                    "Rules change, so confirm on the official page before you apply or pay anyone."}
