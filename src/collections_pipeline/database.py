"""Load the ERP and CRM exports into SQLite and build the SQL views."""
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCHEMA = """
CREATE TABLE IF NOT EXISTS action_log (
    reference TEXT, step TEXT, run_date TEXT, PRIMARY KEY (reference, step)
);
DROP VIEW IF EXISTS unapplied_cash; DROP VIEW IF EXISTS aging; DROP VIEW IF EXISTS receivables;
DROP TABLE IF EXISTS erp_invoices; DROP TABLE IF EXISTS crm_customers;
DROP TABLE IF EXISTS erp_payments; DROP TABLE IF EXISTS agreed_rates; DROP TABLE IF EXISTS settings;
CREATE TABLE erp_invoices (invoice_no TEXT, load_no TEXT, customer_id TEXT, invoice_date TEXT, amount REAL);
CREATE TABLE crm_customers (customer_id TEXT PRIMARY KEY, name TEXT, terms_days INTEGER, ap_contact TEXT);
CREATE TABLE erp_payments (payment_id TEXT PRIMARY KEY, payment_date TEXT, customer_id TEXT, invoice_ref TEXT, amount REAL);
CREATE TABLE agreed_rates (load_no TEXT PRIMARY KEY, agreed_rate REAL);
CREATE TABLE settings (as_of TEXT);
"""
TABLES = ("erp_invoices", "crm_customers", "erp_payments", "agreed_rates")


def load(data_dir, as_of, db_path=":memory:"):
    """Reload the source tables. The action log is the only table kept between runs."""
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for table in TABLES:
        with open(Path(data_dir) / f"{table}.csv", newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source))
        columns = list(rows[0])
        marks = ",".join("?" * len(columns))
        db.executemany(
            f"INSERT INTO {table} ({','.join(columns)}) VALUES ({marks})",
            [[row[c] for c in columns] for row in rows],
        )
    db.execute("INSERT INTO settings VALUES (?)", (as_of,))

    unknown = db.execute(
        "SELECT DISTINCT TRIM(customer_id) FROM erp_invoices "
        "WHERE TRIM(customer_id) NOT IN (SELECT customer_id FROM crm_customers)"
    ).fetchall()
    if unknown:
        raise ValueError(f"Customers in the ERP but not in the CRM: {[r[0] for r in unknown]}")

    for script in sorted((ROOT / "sql").glob("*.sql")):
        db.executescript(script.read_text(encoding="utf-8"))
    db.commit()
    return db
