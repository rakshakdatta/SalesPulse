"""Read the source workbook and load date ranges into the database."""
from contextlib import contextmanager
from datetime import date

import pandas as pd
import psycopg

from salespulse import config, db
from salespulse.validate import clean

RENAME = {
    "Invoice": "invoice",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_ts",
    "Price": "price",
    "Customer ID": "customer_id",
    "Country": "country",
}


def combine_sheets(sheets: list[pd.DataFrame]) -> pd.DataFrame:
    """The two yearly sheets repeat 1-9 Dec 2010. Keep the later sheet's copy of the overlap."""
    ordered = sorted(sheets, key=lambda s: s["invoice_ts"].min())
    parts = []
    for current, following in zip(ordered, ordered[1:] + [None]):
        if following is not None:
            current = current[current["invoice_ts"] < following["invoice_ts"].min()]
        parts.append(current)
    return pd.concat(parts, ignore_index=True)


def read_source(path=config.DATA_FILE, cache=config.CACHE_FILE) -> pd.DataFrame:
    """Reading Excel takes minutes, so the combined result is cached as Parquet."""
    if cache.exists() and cache.stat().st_mtime >= path.stat().st_mtime:
        return pd.read_parquet(cache)
    sheets = pd.read_excel(path, sheet_name=None, dtype={"Invoice": str, "StockCode": str, "Description": str})
    frame = combine_sheets([s.rename(columns=RENAME) for s in sheets.values()])
    frame.to_parquet(cache, index=False)
    return frame


@contextmanager
def recorded_run(conn: psycopg.Connection, day: date):
    """Do the block's work in one transaction; if it fails, log that after the rollback."""
    try:
        with conn.transaction():
            yield
    except Exception as error:
        conn.execute(
            "INSERT INTO pipeline_runs (data_date, status, error) VALUES (%s, 'failed', %s)",
            (day, str(error)[:500]),
        )
        raise


def load_range(conn: psycopg.Connection, source: pd.DataFrame, start: date, end: date) -> tuple[int, int]:
    """Delete and reload the days start..end in one transaction, so reruns are safe."""
    days = source["invoice_ts"].dt.date
    good, rejected = clean(source[(days >= start) & (days <= end)])
    with conn.transaction():
        conn.execute("DELETE FROM sales WHERE sale_date BETWEEN %s AND %s", (start, end))
        conn.execute("DELETE FROM rejected_rows WHERE sale_date BETWEEN %s AND %s", (start, end))
        loaded = db.copy_frame(conn, "sales", good)
        refused = db.copy_frame(conn, "rejected_rows", rejected)
        conn.execute(
            "INSERT INTO pipeline_runs (data_date, status, rows_loaded, rows_rejected) "
            "VALUES (%s, 'success', %s, %s)",
            (end, loaded, refused),
        )
    return loaded, refused
