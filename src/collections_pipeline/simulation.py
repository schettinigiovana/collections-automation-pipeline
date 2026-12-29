"""Compare a manual collections process with the automated one on a synthetic portfolio.

Both scenarios use the same invoices and the same customer behavior. Only the process
parameters change. The behavior and process numbers are ASSUMPTIONS, not measured data.
"""
import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from statistics import mean


@dataclass(frozen=True)
class Process:
    first_contact: tuple      # days after the due date (min, max)
    contact_gap: int          # days between contacts
    dispute_prevention: float # share of billing errors caught before the invoice is sent
    dispute_days: tuple       # days to solve a billing error after it is found (min, max)
    cash_application: tuple   # days to match a payment to its invoice (min, max)


MANUAL = Process((10, 25), 18, 0.0, (15, 40), (3, 8))
AUTOMATED = Process((-7, -7), 8, 0.80, (7, 15), (0, 2))

START, MONTHS, WARMUP = date(2025, 1, 1), 18, 6
# Share of invoices by reason for paying late.
BEHAVIOR = {"on_time": 0.345, "forgets": 0.38, "billing_error": 0.165, "cash_flow": 0.045, "distressed": 0.065}


def portfolio(seed, invoices=3000):
    rng = random.Random(seed)
    days = MONTHS * 30
    result = []
    for _ in range(invoices):
        result.append(dict(
            issued=rng.randrange(days), terms=rng.choice([15, 30, 30, 30, 45, 45, 60]),
            amount=rng.randrange(850, 4600, 25),
            reason=rng.choices(list(BEHAVIOR), list(BEHAVIOR.values()))[0],
            u=[rng.random() for _ in range(6)],
        ))
    return result


def between(limits, u):
    return round(limits[0] + (limits[1] - limits[0]) * u)


def paid_on(inv, p):
    """Day when the payment is applied to the invoice."""
    due, u = inv["issued"] + inv["terms"], inv["u"]
    first = due + between(p.first_contact, u[0])
    if inv["reason"] == "on_time":
        paid = due - between((0, 5), u[1])
    elif inv["reason"] == "forgets":
        # Pays a few days after the 1st, 2nd or 3rd contact, never before the due date.
        contacts = 0 if u[2] < 0.55 else 1 if u[2] < 0.85 else 2
        paid = max(due, first + contacts * p.contact_gap + between((2, 8), u[1]))
    elif inv["reason"] == "billing_error":
        if u[3] < p.dispute_prevention:
            paid = due
        else:
            paid = max(due, first + between(p.dispute_days, u[1]) + between((5, 20), u[4]))
    elif inv["reason"] == "distressed":
        paid = due + between((95, 160), u[1])  # no process change helps here
    else:  # cash_flow: needs a payment plan, reached after three contacts
        paid = max(due, first) + 3 * p.contact_gap + between((5, 70), u[1])
    return paid + between(p.cash_application, u[5])


def measure(invoices, p):
    paid = [(i, paid_on(i, p)) for i in invoices]
    dso = []
    for month in range(WARMUP, MONTHS + 1):
        end = month * 30
        receivables = sum(i["amount"] for i, d in paid if i["issued"] < end <= d)
        billed = sum(i["amount"] for i, _ in paid if end - 90 <= i["issued"] < end)
        dso.append(receivables / billed * 90)
    # Delinquency: share of the billed amount still unpaid 90 days after the due date.
    window = [(i, d) for i, d in paid if i["issued"] >= WARMUP * 30]
    late = sum(i["amount"] for i, d in window if d > i["issued"] + i["terms"] + 90)
    return dict(dso=mean(dso), dso_by_month=dso, delinquency=late / sum(i["amount"] for i, _ in window))


def compare(seed=1, automated=AUTOMATED):
    invoices = portfolio(seed)
    before, after = measure(invoices, MANUAL), measure(invoices, automated)
    return dict(before=before, after=after,
                dso_change=after["dso"] / before["dso"] - 1,
                delinquency_change=after["delinquency"] / before["delinquency"] - 1)


def ablation(seeds=range(1, 21)):
    """Average result when only one part of the automation is switched on."""
    parts = {
        "Dunning cadence only": replace(MANUAL, first_contact=AUTOMATED.first_contact, contact_gap=AUTOMATED.contact_gap),
        "Billing validation only": replace(MANUAL, dispute_prevention=AUTOMATED.dispute_prevention, dispute_days=AUTOMATED.dispute_days),
        "Cash application only": replace(MANUAL, cash_application=AUTOMATED.cash_application),
        "All together": AUTOMATED,
    }
    out = {}
    for name, process in parts.items():
        runs = [compare(s, process) for s in seeds]
        out[name] = {k: [r[k] for r in runs] for k in ("dso_change", "delinquency_change")}
    return out
