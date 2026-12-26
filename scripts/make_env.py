"""Create .env with random local database passwords. Never overwrites an existing file."""
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env = root / ".env"

if env.exists():
    print(".env already exists, leaving it unchanged")
else:
    owner, reader = secrets.token_hex(16), secrets.token_hex(16)
    env.write_text(
        f"POSTGRES_PASSWORD={owner}\n"
        f"DATABASE_URL=postgresql://salespulse:{owner}@127.0.0.1:5433/salespulse\n"
        f"READONLY_PASSWORD={reader}\n"
        f"READONLY_DATABASE_URL=postgresql://salespulse_readonly:{reader}@127.0.0.1:5433/salespulse\n"
        "GEMINI_API_KEY=\n"
        "GEMINI_MODEL=gemini-3.5-flash-lite\n",
        encoding="utf-8",
    )
    print(".env created")
