"""Phase 0 check: connect to the database and run SELECT 1."""
from salespulse import db

with db.connect() as conn:
    print("SELECT 1 ->", conn.execute("SELECT 1").fetchone()[0])
