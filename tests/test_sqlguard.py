import pytest

from salespulse.assistant import extract_sql
from salespulse.sqlguard import UnsafeSQL, check_sql, with_row_limit


@pytest.mark.parametrize("query", [
    "SELECT sum(revenue) FROM reporting.daily_sales",
    "select country, round(sum(revenue), 2) from sales_lines where description ilike '%mug%' "
    "and not is_cancellation group by country order by 2 desc limit 5",
    "WITH m AS (SELECT date_trunc('month', day) AS month, sum(revenue) AS r FROM daily_sales GROUP BY 1) "
    "SELECT to_char(month, 'YYYY-MM'), r - lag(r) OVER (ORDER BY month) FROM m",
    "SELECT extract(dow FROM day), count(*) FILTER (WHERE orders = 0) FROM daily_sales GROUP BY 1",
])
def test_safe_queries_pass(query):
    assert check_sql(query)


@pytest.mark.parametrize("query", [
    "DELETE FROM reporting.sales_lines",
    "UPDATE sales_lines SET price = 0",
    "DROP VIEW reporting.daily_sales",
    "INSERT INTO sales_lines VALUES (1)",
    "SELECT 1; DROP TABLE sales",
    "WITH x AS (DELETE FROM sales RETURNING *) SELECT * FROM x",
    "SELECT * INTO copy_table FROM daily_sales",
    "SELECT * FROM daily_sales FOR UPDATE",
    "SELECT * FROM public.sales",
    "SELECT customer_id FROM sales",
    "SELECT * FROM pg_catalog.pg_roles",
    "SELECT pg_sleep(100)",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT set_config('statement_timeout', '0', false)",
    "SELECT current_user",
    "SELECT version()",
    "SELECT 1 UNION SELECT 2",
    "WITH pg_roles AS (SELECT * FROM pg_roles) SELECT * FROM pg_roles",
    'WITH "PG_USER" AS (SELECT * FROM pg_user) SELECT * FROM "PG_USER"',
    "SELECT * FROM daily_sales WHERE day IN (WITH pg_settings AS (SELECT * FROM pg_settings) SELECT current_date FROM pg_settings)",
    "SELECT 10::regrole",
    "SELECT CAST('pg_authid' AS regclass)",
    "not sql at all (",
    "",
])
def test_unsafe_queries_are_blocked(query):
    with pytest.raises(UnsafeSQL):
        check_sql(query)


def test_row_limit_and_fence_handling():
    assert with_row_limit("SELECT 1").endswith("LIMIT 200")
    assert extract_sql("```sql\nSELECT 1;\n```") == "SELECT 1"
