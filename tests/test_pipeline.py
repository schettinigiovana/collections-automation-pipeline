"""The expected numbers come from the solved Excel exercise that started this project."""
from collections_pipeline.database import ROOT, load
from collections_pipeline.engine import current_step, load_cadence, run
from collections_pipeline.simulation import ablation, compare

DATA = ROOT / "data" / "training"


def scalar(db, sql):
    return db.execute(sql).fetchone()[0]


def test_numbers_match_the_excel_exercise():
    db = load(DATA, "2026-12-31")
    assert scalar(db, "SELECT COUNT(*) FROM erp_invoices") - scalar(db, "SELECT COUNT(*) FROM receivables") == 3
    assert scalar(db, "SELECT SUM(amount) FROM receivables") == 144715
    assert scalar(db, "SELECT SUM(open_balance) FROM receivables") == 73728
    assert scalar(db, "SELECT SUM(past_due) FROM aging") == 40603
    assert scalar(db, "SELECT SUM(d90_plus) FROM aging") == 5213
    assert scalar(db, "SELECT customer FROM aging ORDER BY past_due DESC") == "Ironwood Building Supply"
    assert scalar(db, "SELECT SUM(rate_difference) FROM receivables WHERE rate_difference > 0") == 890
    assert scalar(db, "SELECT SUM(amount) FROM unapplied_cash") == 5415


def test_our_own_errors_are_not_sent_to_customers():
    tasks, contacts = run(load(DATA, "2026-12-31"), load_cadence())
    contacted = {i for c in contacts for i in c["invoices"]}
    held = {t["reference"] for t in tasks if t["step"] in ("CREDIT_MEMO", "FIX_INVOICE")}
    assert sum(t["step"] == "CREDIT_MEMO" for t in tasks) == 4
    assert not contacted & held
    assert "INV-20013" not in contacted  # paid with a typo in the invoice number


def test_manager_review_is_never_a_customer_message():
    tasks, contacts = run(load(DATA, "2026-12-31"), load_cadence())
    reviewed = {t["reference"] for t in tasks if "manager decides" in t["note"]}
    assert "INV-20004" in reviewed
    assert not reviewed & {i for c in contacts for i in c["invoices"]}


def test_later_payments_do_not_change_an_earlier_date():
    db = load(DATA, "2026-10-31")
    assert scalar(db, "SELECT MAX(invoice_date) FROM receivables") <= "2026-10-31"
    assert scalar(db, "SELECT COUNT(*) FROM unapplied_cash") == 0


def test_one_contact_per_customer():
    _, contacts = run(load(DATA, "2026-12-31"), load_cadence())
    customers = [c["customer_id"] for c in contacts]
    assert len(customers) == len(set(customers))


def test_second_run_on_the_same_day_repeats_nothing(tmp_path):
    db_path = tmp_path / "log.db"
    first = run(load(DATA, "2026-12-31", db_path), load_cadence())
    second = run(load(DATA, "2026-12-31", db_path), load_cadence())
    assert first[0] and first[1]
    assert second == ([], [])


def test_cadence_boundaries():
    cadence = load_cadence()["segments"]["standard"]
    assert current_step(-8, cadence) is None
    assert current_step(-7, cadence)["step"] == "R-7"
    assert current_step(0, cadence)["step"] == "R-7"
    assert current_step(14, cadence)["step"] == "D+7"
    assert current_step(200, cadence)["step"] == "D+90"


def test_simulation_is_reproducible_and_near_the_target():
    assert compare(1) == compare(1)
    everything = ablation(range(1, 6))["All together"]
    for metric in everything.values():
        assert all(-0.45 < value < -0.25 for value in metric)
