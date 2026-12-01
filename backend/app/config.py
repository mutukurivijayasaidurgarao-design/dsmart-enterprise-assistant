
import os
from pathlib import Path

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://app:app@localhost:54329/enterprise"
)

READONLY_DB_USER = os.getenv("READONLY_DB_USER", "assistant_reader")
READONLY_DB_PASSWORD = os.getenv(
    "READONLY_DB_PASSWORD",
    "readonly-local-change-me"
)

USER_ONE_KEY = os.getenv("USER_ONE_KEY", "dsmart-user-one-local")
USER_TWO_KEY = os.getenv("USER_TWO_KEY", "dsmart-user-two-local")

CLOUDFLARE_ACCOUNT_ID = os.getenv(
    "CLOUDFLARE_ACCOUNT_ID",
    "a2396b3d23d6c219b42e6e39ac51edf7"
)

OPENAI_MODEL = os.getenv(
    "OPENAI_MODEL",
    "@cf/google/gemma-4-26b-a4b-it"
)

OPENAI_BASE_URL = os.getenv(
    "OPENAI_BASE_URL",
    f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/v1"
).rstrip("/")

CORS_ORIGINS = [
    x.strip()
    for x in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000"
    ).split(",")
    if x.strip()
]

STORAGE_DIR = Path(
    os.getenv(
        "STORAGE_DIR",
        str(Path(__file__).resolve().parents[2] / "storage")
    )
)

SHARED_DOCUMENTS_DIR = Path(
    os.getenv(
        "SHARED_DOCUMENTS_DIR",
        str(Path(__file__).resolve().parents[2] / "documents")
    )
)

SQL_MAX_ROWS = int(os.getenv("SQL_MAX_ROWS", "200"))
SQL_TIMEOUT_MS = int(os.getenv("SQL_TIMEOUT_MS", "5000"))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
