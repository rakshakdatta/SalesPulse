"""Settings come from environment variables, falling back to a local .env file."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_FILE = ROOT / "data" / "online_retail_II.xlsx"
CACHE_FILE = ROOT / "data" / "combined.parquet"
SQL_DIR = ROOT / "sql"
EVAL_DIR = ROOT / "eval"


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def get(name: str, default: str | None = None) -> str:
    load_env()
    value = os.environ.get(name) or default
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to .env (see .env.example).")
    return value
