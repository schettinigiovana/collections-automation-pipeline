DROP VIEW IF EXISTS aging;
CREATE VIEW aging AS
SELECT customer_id, customer,
       SUM(CASE WHEN days_past_due <= 0 THEN open_balance ELSE 0 END) AS current_balance,
       SUM(CASE WHEN days_past_due BETWEEN 1 AND 30 THEN open_balance ELSE 0 END) AS d1_30,
       SUM(CASE WHEN days_past_due BETWEEN 31 AND 60 THEN open_balance ELSE 0 END) AS d31_60,
       SUM(CASE WHEN days_past_due BETWEEN 61 AND 90 THEN open_balance ELSE 0 END) AS d61_90,
       SUM(CASE WHEN days_past_due > 90 THEN open_balance ELSE 0 END) AS d90_plus,
       SUM(open_balance) AS total_open,
       SUM(CASE WHEN days_past_due > 0 THEN open_balance ELSE 0 END) AS past_due,
       MAX(CASE WHEN open_balance > 0 THEN days_past_due END) AS oldest_days
FROM receivables
GROUP BY customer_id, customer;
