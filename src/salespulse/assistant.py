"""Plain-English questions -> Gemini writes SQL -> the SQL is checked -> read-only execution."""
import re

import pandas as pd
import psycopg

from salespulse import config, db
from salespulse.sqlguard import check_sql, with_row_limit

DEFAULT_MODEL = "gemini-3.5-flash-lite"

SCHEMA = """
reporting.daily_sales(day date, revenue numeric, gross_revenue numeric, orders int, units bigint, avg_order_value numeric)
  one row per calendar day, closed days have zeros. revenue is net of cancellations, gross_revenue excludes them.
reporting.sales_lines(sale_date date, invoice text, stock_code text, description text, country text,
                      quantity int, price numeric, revenue numeric, is_cancellation boolean)
  one row per invoice line. Cancellations have negative quantity and revenue.
reporting.anomalies(day date, revenue numeric, expected numeric, score float8, is_anomaly boolean, direction text)
  direction is 'spike' or 'drop' when is_anomaly is true.
reporting.forecasts(made_on date, target_date date, model text, revenue numeric)
  model is 'lightgbm', 'weekday_average' or 'seasonal_naive'. The newest forecast has the largest made_on.
"""

SYSTEM = f"""You translate questions about an online shop into one PostgreSQL query.
Views you may use (nothing else exists):
{SCHEMA}
Rules:
- Reply with a single SELECT statement and nothing else. No explanation.
- "Revenue" means net revenue. An "order" is a distinct invoice that is not a cancellation.
- Product names are upper case in description; match them with ILIKE.
- Countries are written like 'United Kingdom', 'EIRE', 'Germany'.
- The data is historical (December 2009 to December 2011), so never assume today's date.
- Round money to 2 decimals.
- If the question cannot be answered from these views, reply exactly: CANNOT_ANSWER
"""


def extract_sql(text: str) -> str:
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else text).strip().rstrip(";").strip()


def generate_sql(question: str) -> str:
    from google import genai

    client = genai.Client(api_key=config.get("GEMINI_API_KEY"))
    reply = client.interactions.create(
        model=config.get("GEMINI_MODEL", DEFAULT_MODEL),
        system_instruction=SYSTEM,
        input=question,
        store=False,
    )
    return extract_sql(reply.output_text or "")


def run_query(conn: psycopg.Connection, query: str) -> pd.DataFrame:
    """Check the SQL, then run it with a timeout and a row limit."""
    safe = check_sql(query)
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '5s'")
        conn.execute("SET LOCAL search_path = reporting")
        return db.query_frame(conn, with_row_limit(safe))


def answer(question: str, conn: psycopg.Connection) -> tuple[str, pd.DataFrame | None]:
    query = generate_sql(question)
    if query.upper().startswith("CANNOT_ANSWER"):
        return query, None
    return query, run_query(conn, query)
