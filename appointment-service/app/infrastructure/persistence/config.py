from pathlib import Path
import os

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

load_dotenv(ENV_FILE)

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable is not set")