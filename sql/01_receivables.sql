-- One clean row per invoice: duplicates removed, IDs trimmed, payments applied,
-- billed amount compared with the agreed rate.
DROP VIEW IF EXISTS receivables;
CREATE VIEW receivables AS
WITH unique_invoices AS (
    SELECT invoice_no, load_no, TRIM(customer_id) AS customer_id, invoice_date, amount,
           ROW_NUMBER() OVER (PARTITION BY invoice_no ORDER BY erp_invoices.rowid) AS copy_no
    FROM erp_invoices CROSS JOIN settings
    WHERE invoice_date <= as_of
),
paid AS (
    SELECT invoice_ref, SUM(amount) AS paid
    FROM erp_payments CROSS JOIN settings
    WHERE payment_date <= as_of
    GROUP BY invoice_ref
)
SELECT i.invoice_no, i.load_no, i.customer_id, c.name AS customer, c.ap_contact,
       i.invoice_date,
       DATE(i.invoice_date, '+' || c.terms_days || ' days') AS due_date,
       i.amount,
       COALESCE(p.paid, 0) AS paid,
       ROUND(i.amount - COALESCE(p.paid, 0), 2) AS open_balance,
       ROUND(i.amount - r.agreed_rate, 2) AS rate_difference,
       CAST(JULIANDAY(s.as_of) - JULIANDAY(DATE(i.invoice_date, '+' || c.terms_days || ' days')) AS INTEGER) AS days_past_due
FROM unique_invoices i
JOIN crm_customers c ON c.customer_id = i.customer_id
LEFT JOIN agreed_rates r ON r.load_no = i.load_no
LEFT JOIN paid p ON p.invoice_ref = i.invoice_no
CROSS JOIN settings s
WHERE i.copy_no = 1;
