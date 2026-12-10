from math import isfinite
from pathlib import Path
import os

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

load_dotenv(ENV_FILE)


DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable is not set")


RABBITMQ_URL = os.getenv("RABBITMQ_URL")

if not RABBITMQ_URL:
    raise RuntimeError("RABBITMQ_URL environment variable is not set")


MS2_BASE_URL = os.getenv(
    "MS2_BASE_URL",
    "http://localhost:8002",
).rstrip("/")

try:
    MS2_TIMEOUT_SECONDS = float(
        os.getenv("MS2_TIMEOUT_SECONDS", "5.0")
    )
except ValueError as exc:
    raise RuntimeError(
        "MS2_TIMEOUT_SECONDS must be a valid number"
    ) from exc

if not isfinite(MS2_TIMEOUT_SECONDS) or MS2_TIMEOUT_SECONDS <= 0:
    raise RuntimeError(
        "MS2_TIMEOUT_SECONDS must be a finite number greater than zero"
    )


MS3_TO_MS2_INTERNAL_TOKEN = os.getenv(
    "MS3_TO_MS2_INTERNAL_TOKEN"
)
