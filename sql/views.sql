-- Everything the dashboard and the assistant may read. No customer IDs here.
CREATE SCHEMA IF NOT EXISTS reporting;

CREATE OR REPLACE VIEW reporting.sales_lines AS
SELECT sale_date, invoice, stock_code, description, country, quantity, price,
       (quantity * price)::numeric(14, 2) AS revenue,
       is_cancellation
FROM public.sales;

-- One row per calendar day. Days with no trading appear with zeros.
CREATE OR REPLACE VIEW reporting.daily_sales AS
WITH bounds AS (
    SELECT (SELECT min(sale_date) FROM public.sales) AS first_day,
           greatest(
               (SELECT max(sale_date) FROM public.sales),
               (SELECT max(data_date) FROM public.pipeline_runs WHERE status = 'success')
           ) AS last_day
),
calendar AS (
    SELECT generate_series(first_day, last_day, interval '1 day')::date AS day
    FROM bounds
),
totals AS (
    SELECT sale_date,
           sum(quantity * price)                                       AS revenue,
           sum(quantity * price) FILTER (WHERE NOT is_cancellation)    AS gross_revenue,
           count(DISTINCT invoice) FILTER (WHERE NOT is_cancellation)  AS orders,
           sum(quantity)                                               AS units
    FROM public.sales
    GROUP BY sale_date
)
SELECT c.day,
       coalesce(t.revenue, 0)::numeric(14, 2)       AS revenue,
       coalesce(t.gross_revenue, 0)::numeric(14, 2) AS gross_revenue,
       coalesce(t.orders, 0)::integer               AS orders,
       coalesce(t.units, 0)::bigint                 AS units,
       coalesce(t.gross_revenue / nullif(t.orders, 0), 0)::numeric(14, 2) AS avg_order_value
FROM calendar c
LEFT JOIN totals t ON t.sale_date = c.day;

CREATE OR REPLACE VIEW reporting.anomalies AS
SELECT day, revenue, expected, score, is_anomaly, direction FROM public.anomalies;

CREATE OR REPLACE VIEW reporting.forecasts AS
SELECT made_on, target_date, model, revenue FROM public.forecasts;
