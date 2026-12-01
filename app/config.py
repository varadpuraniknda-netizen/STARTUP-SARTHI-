"""Application configuration loaded from environment variables and defaults."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Load simple KEY=VALUE pairs from .env if present without overriding existing env vars."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


_load_dotenv()

APP_NAME: str = os.getenv("APP_NAME", "Startup Sarthi")
APP_TAGLINE: str = "Your Guide to Startup Success"
APP_ENV: str = os.getenv("APP_ENV", "development")
SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-startupsarthi-change-in-production-9f8a7b")

IS_VERCEL: bool = bool(os.getenv("VERCEL"))
_DEFAULT_DB = "/tmp/startupsarthi.db" if IS_VERCEL else "data/startupsarthi.db"
_raw_db_path = os.getenv("DATABASE_PATH", _DEFAULT_DB)
DATABASE_PATH: Path = (
    Path(_raw_db_path) if Path(_raw_db_path).is_absolute() else (BASE_DIR / _raw_db_path)
).resolve()
DATASET_CSV_PATH: Path = (BASE_DIR / os.getenv("DATASET_CSV_PATH", "data/india_startup_funding_sample.csv")).resolve()

OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

ENABLE_DEMO_MODE: bool = os.getenv("ENABLE_DEMO_MODE", "true").lower() in ("1", "true", "yes")

IDEA_VALIDATION_WEIGHTS: dict[str, int] = {
    "problem_clarity": 20,
    "customer_definition": 20,
    "market_evidence": 20,
    "competitive_differentiation": 15,
    "financial_feasibility": 15,
    "execution_readiness": 10,
}

ROADMAP_STAGES: list[str] = [
    "Idea Development",
    "Market Research",
    "Idea Validation",
    "Business Planning",
    "Financial Planning",
    "Legal Preparation",
    "MVP Development",
    "Marketing",
    "Business Launch",
    "Growth",
]
