"""Message templates. Nothing is sent: the pipeline only writes drafts."""

OPENING = {
    "reminder": "This is a friendly reminder that the invoices below will be due soon.",
    "due_notice": "Our records show that the invoices below are now past due.",
    "follow_up": "I'm following up on the past-due invoices below.",
    "escalation": "The invoices below are still open, and I'd like to agree on a payment date with you.",
}
CALL_GOAL = {
    "call_script": "Ask what is blocking payment and agree on a date.",
    "final_notice": "Explain that the account goes to management review without a payment date.",
}


def draft(template, contact, invoices, unapplied):
    call = template in CALL_GOAL
    if call:
        lines = [f"Call with {contact}. Goal: {CALL_GOAL[template]}", ""]
    else:
        lines = [f"Hi {contact.split()[0]},", "", OPENING[template], ""]
    for i in invoices:
        days = i["days_past_due"]
        status = f"{days} days past due" if days > 0 else f"due on {i['due_date']}"
        lines.append(f"- {i['invoice_no']} | ${i['open_balance']:,.2f} | {status}")
    lines += ["", f"Total: ${sum(i['open_balance'] for i in invoices):,.2f}"]
    if call:
        if unapplied:
            lines += ["", f"Also ask for the remittance advice for ${unapplied:,.2f} received without a valid invoice number."]
        return "\n".join(lines + ["", "After the call: send a summary with the agreed dates."])
    if unapplied:
        lines += ["", f"We also received ${unapplied:,.2f} that we could not match to an invoice. "
                      "Could you send us the remittance advice?"]
    lines += ["", "Could you confirm the expected payment date?", "", "Thank you,", "Accounts Receivable"]
    return "\n".join(lines)
