"""Decide the next collections action for each invoice and customer."""
import json
from collections import defaultdict

from .database import ROOT
from .messages import draft


def load_cadence(path=ROOT / "config" / "cadence.json"):
    with open(path, encoding="utf-8") as source:
        return json.load(source)


def segment(account, rule):
    share = account["past_due"] / account["total_open"] if account["total_open"] > 0 else 0
    very_late = (account["oldest_days"] or 0) > rule["max_days_past_due"]
    concentrated = share >= rule["min_past_due_share"]
    if account["past_due"] >= rule["min_past_due_amount"] and (very_late or concentrated):
        return "high_risk"
    return "standard"


def internal_tasks(db):
    """Problems on our side. They must be fixed before we contact the customer."""
    tasks, on_hold = [], set()

    def add(ref, step, customer_id, amount, note):
        tasks.append(dict(reference=ref, step=step, customer_id=customer_id, amount=amount, note=note))

    for r in db.execute("SELECT * FROM receivables ORDER BY invoice_no"):
        balance, diff = r["open_balance"], r["rate_difference"] or 0
        if balance < 0:
            add(r["invoice_no"], "CREDIT_BALANCE", r["customer_id"], -balance, "Overpaid: refund or apply to another invoice")
        elif balance > 0 and diff > 0:
            on_hold.add(r["invoice_no"])
            if balance == diff:
                add(r["invoice_no"], "CREDIT_MEMO", r["customer_id"], diff, "Customer paid the agreed rate: issue a credit memo")
            else:
                add(r["invoice_no"], "FIX_INVOICE", r["customer_id"], diff, "Billed above the agreed rate: correct before collecting")
        elif balance > 0 and diff < 0:
            add(r["invoice_no"], "REVIEW_RATE", r["customer_id"], -diff, "Billed below the agreed rate: confirm with Operations")
    for p in db.execute("SELECT * FROM unapplied_cash ORDER BY payment_id"):
        note = "No valid invoice number: ask for the remittance advice"
        if p["suggested_invoice"]:
            on_hold.add(p["suggested_invoice"])
            note = f"Probable typo, confirm and apply to {p['suggested_invoice']}"
        add(p["payment_id"], "APPLY_CASH", p["customer_id"], p["amount"], note)
    return tasks, on_hold


def current_step(days_past_due, cadence):
    """Latest step already reached. A late start sends one message, not the whole backlog."""
    reached = [s for s in cadence if s["day"] <= days_past_due]
    return max(reached, key=lambda s: s["day"]) if reached else None


def run(db, cadence):
    """Return (internal tasks, customer contacts) that are new in this run, and log them."""
    as_of = db.execute("SELECT as_of FROM settings").fetchone()[0]
    done = {(r["reference"], r["step"]) for r in db.execute("SELECT reference, step FROM action_log")}
    accounts = {r["customer_id"]: r for r in db.execute("SELECT * FROM aging")}

    tasks, on_hold = internal_tasks(db)
    new_tasks = [t for t in tasks if (t["reference"], t["step"]) not in done]

    unapplied = defaultdict(float)
    for p in db.execute("SELECT customer_id, amount FROM unapplied_cash WHERE suggested_invoice IS NULL"):
        unapplied[p["customer_id"]] += p["amount"]

    due_steps = defaultdict(list)
    for r in db.execute("SELECT * FROM receivables WHERE open_balance > 0 ORDER BY due_date"):
        if r["invoice_no"] in on_hold:
            continue
        name = segment(accounts[r["customer_id"]], cadence["high_risk_rule"])
        step = current_step(r["days_past_due"], cadence["segments"][name])
        if not step or (r["invoice_no"], step["step"]) in done:
            continue
        if step["channel"] == "review":
            new_tasks.append(dict(reference=r["invoice_no"], step=step["step"], customer_id=r["customer_id"],
                                  amount=r["open_balance"],
                                  note=f"{r['days_past_due']} days past due: manager decides credit hold, payment plan or legal action"))
        else:
            due_steps[r["customer_id"]].append((r, step, name))

    contacts = []
    for customer_id, items in due_steps.items():
        # One contact per customer per run, led by the most advanced step.
        _, lead, name = max(items, key=lambda x: x[1]["day"])
        invoices = [r for r, _, _ in items]
        contacts.append(dict(
            customer_id=customer_id, customer=invoices[0]["customer"], contact=invoices[0]["ap_contact"],
            segment=name, step=lead["step"], channel=lead["channel"], template=lead["template"],
            invoices=[r["invoice_no"] for r in invoices],
            amount=round(sum(r["open_balance"] for r in invoices), 2),
            past_due=round(sum(r["open_balance"] for r in invoices if r["days_past_due"] > 0), 2),
            oldest_days=max(r["days_past_due"] for r in invoices),
            message=draft(lead["template"], invoices[0]["ap_contact"], invoices, unapplied[customer_id]),
        ))
    contacts.sort(key=lambda c: (-c["past_due"], -c["amount"]))

    log = [(t["reference"], t["step"], as_of) for t in new_tasks]
    log += [(r["invoice_no"], s["step"], as_of) for items in due_steps.values() for r, s, _ in items]
    db.executemany("INSERT INTO action_log VALUES (?,?,?)", log)
    db.commit()
    return new_tasks, contacts
