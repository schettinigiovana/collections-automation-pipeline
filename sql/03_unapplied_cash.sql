-- Payments without a valid invoice number. The suggestion fixes letter O typed as zero;
-- a person confirms it, the pipeline never applies it.
DROP VIEW IF EXISTS unapplied_cash;
CREATE VIEW unapplied_cash AS
SELECT p.payment_id, p.payment_date, TRIM(p.customer_id) AS customer_id, p.invoice_ref, p.amount,
       (SELECT r.invoice_no FROM receivables r
        WHERE r.invoice_no = REPLACE(UPPER(p.invoice_ref), 'O', '0')
          AND r.customer_id = TRIM(p.customer_id)) AS suggested_invoice
FROM erp_payments p CROSS JOIN settings s
WHERE p.payment_date <= s.as_of AND NOT EXISTS (SELECT 1 FROM receivables r WHERE r.invoice_no = p.invoice_ref);
