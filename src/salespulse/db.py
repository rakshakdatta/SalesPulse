"""Database access with psycopg 3."""
import pandas as pd
import psycopg
from psycopg import sql

from salespulse import config

READONLY_ROLE = "salespulse_readonly"


def connect(url: str | None = None) -> psycopg.Connection:
    return psycopg.connect(url or config.get("DATABASE_URL"), autocommit=True, connect_timeout=10)


def connect_readonly() -> psycopg.Connection:
    return connect(config.get("READONLY_DATABASE_URL"))


def init_schema(conn: psycopg.Connection, readonly_password: str) -> None:
    with conn.transaction():
        conn.execute((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        conn.execute((config.SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (READONLY_ROLE,)).fetchone()
        verb = sql.SQL("ALTER") if exists else sql.SQL("CREATE")
        conn.execute(
            sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
                verb, sql.Identifier(READONLY_ROLE), sql.Literal(readonly_password)
            )
        )
        conn.execute((config.SQL_DIR / "roles.sql").read_text(encoding="utf-8"))


def copy_frame(conn: psycopg.Connection, table: str, frame: pd.DataFrame) -> int:
    """Bulk load a DataFrame with COPY. Missing values become NULL."""
    if frame.empty:
        return 0
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, frame.columns))
    )
    clean = frame.astype(object).where(frame.notna(), None)
    with conn.cursor() as cur, cur.copy(statement) as copy:
        for row in clean.itertuples(index=False, name=None):
            copy.write_row(row)
    return len(frame)


def query_frame(conn: psycopg.Connection, query: str, params: tuple | None = None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(query, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
