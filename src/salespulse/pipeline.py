"""Load a day, score it, forecast the next week."""
from datetime import date, timedelta

import pandas as pd
import psycopg

from salespulse import ingest, metrics
from salespulse.anomaly import robust_scores
from salespulse.forecast import MODELS


def next_date(conn: psycopg.Connection) -> date | None:
    last = conn.execute("SELECT max(data_date) FROM pipeline_runs WHERE status = 'success'").fetchone()[0]
    return None if last is None else last + timedelta(days=1)


def detect(conn: psycopg.Connection, only: date | None = None) -> int:
    """Store scores for one day, or for every day that has enough history."""
    scores = robust_scores(metrics.revenue_series(conn)).dropna(subset=["score"])
    if only is not None:
        scores = scores[scores.index == pd.Timestamp(only)]
    rows = [
        (day.date(), float(r.revenue), float(r.expected), float(r.score), bool(r.is_anomaly), r.direction if r.is_anomaly else None)
        for day, r in scores.iterrows()
    ]
    with conn.transaction(), conn.cursor() as cur:
        if only is None:
            cur.execute("DELETE FROM anomalies")
        else:
            cur.execute("DELETE FROM anomalies WHERE day = %s", (only,))
        cur.executemany("INSERT INTO anomalies VALUES (%s, %s, %s, %s, %s, %s)", rows)
    return sum(r[4] for r in rows)


def forecast(conn: psycopg.Connection) -> pd.DataFrame:
    """Forecast the seven days after the latest loaded day with both models."""
    history = metrics.revenue_series(conn)
    made_on = history.index[-1].date()
    predictions = pd.DataFrame({name: model(history) for name, model in MODELS.items()})
    rows = [
        (made_on, day.date(), name, round(float(value), 2))
        for name in predictions for day, value in predictions[name].dropna().items()
    ]
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM forecasts WHERE made_on = %s", (made_on,))
        cur.executemany("INSERT INTO forecasts VALUES (%s, %s, %s, %s)", rows)
    return predictions


def run_day(conn: psycopg.Connection, source: pd.DataFrame, day: date) -> tuple[int, int]:
    """Load, score and forecast one day. It counts as done only if all three succeed."""
    with ingest.recorded_run(conn, day):
        loaded, rejected = ingest.load_range(conn, source, day, day)
        detect(conn, only=day)
        forecast(conn)
    return loaded, rejected
