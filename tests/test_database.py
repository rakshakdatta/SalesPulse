"""Integration tests. They use a separate <name>_test database and are skipped without a server."""
import os
from datetime import date
from urllib.parse import urlsplit, urlunsplit

import pandas as pd
import psycopg
import pytest

from salespulse import assistant, config, db, ingest, pipeline

READER_PASSWORD_FALLBACK = "test-only-reader"


def with_db(url: str, name: str, user: str | None = None, password: str | None = None) -> str:
    parts = urlsplit(url)
    netloc = parts.netloc if user is None else f"{user}:{password}@{parts.netloc.rsplit('@', 1)[1]}"
    return urlunsplit((parts.scheme, netloc, f"/{name}", parts.query, ""))


@pytest.fixture(scope="module")
def urls():
    config.load_env()
    owner = os.environ.get("DATABASE_URL")
    if not owner:
        pytest.skip("DATABASE_URL not set")
    password = os.environ.get("READONLY_PASSWORD", READER_PASSWORD_FALLBACK)
    name = urlsplit(owner).path.lstrip("/") + "_test"
    try:
        with db.connect(owner) as conn:
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
                conn.execute(f'CREATE DATABASE "{name}"')
    except psycopg.OperationalError:
        pytest.skip("database server is not reachable")
    test_url = with_db(owner, name)
    with db.connect(test_url) as conn:
        conn.execute("DROP SCHEMA IF EXISTS reporting CASCADE")
        conn.execute("DROP TABLE IF EXISTS sales, rejected_rows, pipeline_runs, anomalies, forecasts")
        db.init_schema(conn, password)
    return test_url, with_db(owner, name, db.READONLY_ROLE, password)


@pytest.fixture
def source():
    base = dict(stock_code="85123A", description="MUG", quantity=2, price=2.5, customer_id=17850.0,
                country="France", invoice_ts=pd.Timestamp("2011-01-03 10:00"))
    return pd.DataFrame([{**base, "invoice": "1001"}, {**base, "invoice": "1002"},
                         {**base, "invoice": "1003", "price": 0.0}])


def test_loading_a_day_twice_changes_nothing(urls, source):
    day = date(2011, 1, 3)
    with db.connect(urls[0]) as conn:
        def counts():
            return [conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("sales", "rejected_rows")]

        ingest.load_range(conn, source, day, day)
        first = counts()
        ingest.load_range(conn, source, day, day)
        assert counts() == first == [2, 1]


@pytest.mark.parametrize("step", ["detect", "forecast"])
def test_half_finished_day_is_not_counted_as_done(urls, source, monkeypatch, step):
    def fail(*args, **kwargs):
        raise RuntimeError("boom")

    with db.connect(urls[0]) as conn:
        conn.execute("TRUNCATE sales, rejected_rows, pipeline_runs, anomalies, forecasts")
        conn.execute("INSERT INTO pipeline_runs (data_date, status) VALUES ('2011-01-02', 'success')")
        monkeypatch.setattr(pipeline, step, fail)
        with pytest.raises(RuntimeError):
            pipeline.run_day(conn, source, date(2011, 1, 3))
        assert pipeline.next_date(conn) == date(2011, 1, 3)
        assert conn.execute("SELECT count(*) FROM sales").fetchone()[0] == 0
        runs = conn.execute("SELECT status FROM pipeline_runs WHERE data_date = '2011-01-03'").fetchall()
        assert runs == [("failed",)]


@pytest.mark.parametrize("statement", [
    "DELETE FROM public.sales",
    "SELECT * FROM public.sales",
    "DELETE FROM reporting.sales_lines",
    "CREATE TABLE public.intruder (x int)",
])
def test_readonly_role_is_blocked_by_the_database_itself(urls, statement):
    with db.connect(urls[1]) as conn:
        conn.execute("SET default_transaction_read_only = off")  # the permissions must hold on their own
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(statement)


def test_assistant_query_path_reads_views(urls):
    with db.connect(urls[1]) as conn:
        result = assistant.run_query(conn, "SELECT count(*) AS n FROM sales_lines")
        assert result["n"].iloc[0] >= 0
        assert "customer_id" not in assistant.run_query(conn, "SELECT * FROM sales_lines").columns
