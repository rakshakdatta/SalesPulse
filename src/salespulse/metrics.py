"""Read the reporting views into pandas."""
import pandas as pd
import psycopg

from salespulse import db


def daily_sales(conn: psycopg.Connection) -> pd.DataFrame:
    frame = db.query_frame(conn, "SELECT * FROM reporting.daily_sales ORDER BY day")
    frame["day"] = pd.to_datetime(frame["day"])
    for column in ("revenue", "gross_revenue", "avg_order_value"):
        frame[column] = frame[column].astype(float)
    return frame.set_index("day")


def revenue_series(conn: psycopg.Connection) -> pd.Series:
    return daily_sales(conn)["revenue"].asfreq("D", fill_value=0.0)


def week_lines(conn: psycopg.Connection, end) -> pd.DataFrame:
    """Lines for the fortnight ending `end`, for the week-on-week summary."""
    return db.query_frame(
        conn,
        "SELECT sale_date, country, coalesce(description, stock_code) AS description, revenue "
        "FROM reporting.sales_lines WHERE sale_date > %s::date - 14 AND sale_date <= %s",
        (end, end),
    )
