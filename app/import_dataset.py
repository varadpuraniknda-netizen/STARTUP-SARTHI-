"""Import Indian Startup Funding Rounds (2015-2026) CSV into historical_startup_funding."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

from app.config import DATASET_CSV_PATH
from app.database import db_session

DATASET_ATTRIBUTION = (
    "Indian Startup Funding Rounds 2015-2026 (fliarbi/indian-startup-funding via Hugging Face)"
)


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    s = str(val).strip()
    if s == "" or s.lower() == "nan":
        return None
    return s


def _clean_int(val: Any) -> int | None:
    s = _clean_str(val)
    if s is None:
        return None
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def _clean_float(val: Any) -> float | None:
    s = _clean_str(val)
    if s is None:
        return None
    try:
        num = float(s)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    except (TypeError, ValueError):
        return None


def import_funding_dataset(
    csv_path: Path | None = None,
    db_path: Path | None = None,
    force_reimport: bool = False,
) -> dict[str, int]:
    """Import all CSV funding rounds into historical_startup_funding, preserving NULLs and deduplicating identical rounds."""
    target_csv = csv_path or DATASET_CSV_PATH
    if not target_csv.exists():
        raise FileNotFoundError(f"Dataset CSV not found at {target_csv}")

    with db_session(db_path) as conn:
        existing_count = conn.execute("SELECT COUNT(*) FROM historical_startup_funding").fetchone()[0]
        if existing_count > 0 and not force_reimport:
            return {"existing": existing_count, "imported": 0, "duplicates_skipped": 0}

        seen_signatures: set[tuple[Any, ...]] = set()
        seen_round_ids: set[str] = set()
        rows_to_insert: list[tuple[Any, ...]] = []
        total_rows = 0
        duplicates_skipped = 0

        with target_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                total_rows += 1
                round_id = _clean_str(row.get("round_id"))
                company_name = _clean_str(row.get("company_name"))
                if not round_id or not company_name:
                    continue

                announced_date = _clean_str(row.get("announced_date"))
                year = _clean_int(row.get("year"))
                company_domain = _clean_str(row.get("company_domain"))
                country = _clean_str(row.get("country"))
                city = _clean_str(row.get("city"))
                sector = _clean_str(row.get("sector"))
                founded_year = _clean_int(row.get("founded_year"))
                stage = _clean_str(row.get("stage"))
                amount_usd = _clean_float(row.get("amount_usd"))
                amount_status = _clean_str(row.get("amount_status"))
                lead_investor = _clean_str(row.get("lead_investor"))
                investor_count = _clean_int(row.get("investor_count"))
                news_mentions = _clean_int(row.get("news_mentions"))
                news_source = _clean_str(row.get("news_source"))
                news_url = _clean_str(row.get("news_url"))
                news_excerpt = _clean_str(row.get("news_excerpt"))
                fliar_profile_url = _clean_str(row.get("fliar_profile_url"))

                signature = (company_name.lower(), announced_date, stage, amount_usd)
                if round_id in seen_round_ids or signature in seen_signatures:
                    duplicates_skipped += 1
                    continue
                seen_round_ids.add(round_id)
                seen_signatures.add(signature)

                rows_to_insert.append(
                    (
                        round_id,
                        announced_date,
                        year,
                        company_name,
                        company_domain,
                        country,
                        city,
                        sector,
                        founded_year,
                        stage,
                        amount_usd,
                        amount_status,
                        lead_investor,
                        investor_count,
                        news_mentions,
                        news_source,
                        news_url,
                        news_excerpt,
                        fliar_profile_url,
                        DATASET_ATTRIBUTION,
                    )
                )

        if force_reimport:
            conn.execute("DELETE FROM historical_startup_funding")

        conn.executemany(
            """
            INSERT OR REPLACE INTO historical_startup_funding (
                round_id, announced_date, year, company_name, company_domain,
                country, city, sector, founded_year, stage, amount_usd,
                amount_status, lead_investor, investor_count, news_mentions,
                news_source, news_url, news_excerpt, fliar_profile_url, dataset_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows_to_insert,
        )

    return {
        "total_csv_rows": total_rows,
        "imported": len(rows_to_insert),
        "duplicates_skipped": duplicates_skipped,
    }
