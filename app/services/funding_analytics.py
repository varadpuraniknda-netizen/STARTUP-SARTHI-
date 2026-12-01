"""SQL analytics, search, filtering, and cross-module intelligence over historical_startup_funding."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.database import db_session


def get_dataset_overview(db_path: Path | None = None) -> dict[str, Any]:
    """Compute core KPI cards and all 8 interactive chart datasets from historical_startup_funding."""
    with db_session(db_path) as conn:
        kpi_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_records,
                COUNT(DISTINCT LOWER(TRIM(company_name))) AS unique_companies,
                COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_disclosed_usd,
                SUM(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS disclosed_rounds,
                SUM(CASE WHEN amount_usd IS NULL THEN 1 ELSE 0 END) AS undisclosed_rounds,
                COUNT(DISTINCT CASE WHEN sector IS NOT NULL AND TRIM(sector) != '' THEN sector END) AS unique_sectors,
                COUNT(DISTINCT CASE WHEN city IS NOT NULL AND TRIM(city) != '' THEN city END) AS unique_cities,
                COUNT(DISTINCT CASE WHEN stage IS NOT NULL AND TRIM(stage) != '' THEN stage END) AS unique_stages,
                MIN(year) AS min_year,
                MAX(year) AS max_year
            FROM historical_startup_funding
            """
        ).fetchone()

        funding_by_year = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    year,
                    COUNT(*) AS rounds,
                    SUM(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS disclosed_rounds,
                    COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE year IS NOT NULL
                GROUP BY year
                ORDER BY year ASC
                """
            ).fetchall()
        ]

        top_sectors = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    sector,
                    COUNT(*) AS rounds,
                    COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                    COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE sector IS NOT NULL AND TRIM(sector) != ''
                GROUP BY sector
                ORDER BY rounds DESC, total_usd DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        top_cities = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    city,
                    COUNT(*) AS rounds,
                    COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                    COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE city IS NOT NULL AND TRIM(city) != ''
                GROUP BY city
                ORDER BY rounds DESC, total_usd DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        stage_distribution = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    stage,
                    COUNT(*) AS rounds,
                    COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE stage IS NOT NULL AND TRIM(stage) != ''
                GROUP BY stage
                ORDER BY rounds DESC
                LIMIT 12
                """
            ).fetchall()
        ]

        top_startups = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    company_name,
                    MAX(sector) AS sector,
                    MAX(city) AS city,
                    COUNT(*) AS rounds,
                    SUM(amount_usd) AS total_usd
                FROM historical_startup_funding
                WHERE amount_usd IS NOT NULL
                GROUP BY LOWER(TRIM(company_name))
                ORDER BY total_usd DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        top_investors = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    lead_investor,
                    COUNT(*) AS rounds,
                    COUNT(DISTINCT LOWER(TRIM(company_name))) AS unique_companies,
                    COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE lead_investor IS NOT NULL AND TRIM(lead_investor) != ''
                GROUP BY lead_investor
                ORDER BY rounds DESC, total_usd DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        activity_over_time = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    SUBSTR(announced_date, 1, 7) AS period,
                    COUNT(*) AS rounds,
                    COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE announced_date IS NOT NULL AND LENGTH(announced_date) >= 7
                GROUP BY SUBSTR(announced_date, 1, 7)
                ORDER BY period ASC
                """
            ).fetchall()
        ]

        founding_year_dist = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    founded_year,
                    COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                    COUNT(*) AS rounds
                FROM historical_startup_funding
                WHERE founded_year IS NOT NULL
                GROUP BY founded_year
                ORDER BY founded_year ASC
                """
            ).fetchall()
        ]

    return {
        "kpis": dict(kpi_row) if kpi_row else {},
        "charts": {
            "funding_by_year": funding_by_year,
            "top_sectors": top_sectors,
            "top_cities": top_cities,
            "stage_distribution": stage_distribution,
            "top_startups": top_startups,
            "top_investors": top_investors,
            "activity_over_time": activity_over_time,
            "founding_year_distribution": founding_year_dist,
        },
    }


def get_filter_options(db_path: Path | None = None) -> dict[str, list[Any]]:
    """Return distinct filter dropdown lists for sectors, cities, years, and stages."""
    with db_session(db_path) as conn:
        sectors = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT sector FROM historical_startup_funding WHERE sector IS NOT NULL AND TRIM(sector) != '' ORDER BY sector ASC"
            ).fetchall()
        ]
        cities = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT city FROM historical_startup_funding WHERE city IS NOT NULL AND TRIM(city) != '' ORDER BY city ASC"
            ).fetchall()
        ]
        years = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT year FROM historical_startup_funding WHERE year IS NOT NULL ORDER BY year DESC"
            ).fetchall()
        ]
        stages = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT stage FROM historical_startup_funding WHERE stage IS NOT NULL AND TRIM(stage) != '' ORDER BY stage ASC"
            ).fetchall()
        ]
    return {"sectors": sectors, "cities": cities, "years": years, "stages": stages}


def search_funding_directory(
    *,
    q: str = "",
    sector: str = "",
    city: str = "",
    year: int | None = None,
    stage: str = "",
    min_amount: float | None = None,
    max_amount: float | None = None,
    disclosure: str = "all",
    sort_by: str = "announced_date",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 25,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Search, filter, sort, and paginate historical_startup_funding records."""
    where_clauses: list[str] = ["1=1"]
    params: list[Any] = []

    if q.strip():
        like = f"%{q.strip()}%"
        where_clauses.append(
            "(company_name LIKE ? OR COALESCE(sector, '') LIKE ? OR COALESCE(lead_investor, '') LIKE ? OR COALESCE(city, '') LIKE ?)"
        )
        params.extend([like, like, like, like])
    if sector.strip():
        where_clauses.append("sector = ?")
        params.append(sector.strip())
    if city.strip():
        where_clauses.append("city = ?")
        params.append(city.strip())
    if year is not None:
        where_clauses.append("year = ?")
        params.append(year)
    if stage.strip():
        where_clauses.append("stage = ?")
        params.append(stage.strip())
    if disclosure == "disclosed":
        where_clauses.append("amount_usd IS NOT NULL")
    elif disclosure == "undisclosed":
        where_clauses.append("amount_usd IS NULL")
    if min_amount is not None:
        where_clauses.append("amount_usd IS NOT NULL AND amount_usd >= ?")
        params.append(min_amount)
    if max_amount is not None:
        where_clauses.append("amount_usd IS NOT NULL AND amount_usd <= ?")
        params.append(max_amount)

    sort_map = {
        "company_name": "LOWER(company_name)",
        "amount_usd": "COALESCE(amount_usd, -1)",
        "announced_date": "announced_date",
        "founded_year": "founded_year",
        "year": "year",
    }
    order_col = sort_map.get(sort_by, "announced_date")
    order_dir = "ASC" if sort_dir.lower() == "asc" else "DESC"

    where_sql = " AND ".join(where_clauses)
    page = max(1, page)
    page_size = min(100, max(10, page_size))
    offset = (page - 1) * page_size

    with db_session(db_path) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM historical_startup_funding WHERE {where_sql}",
            params,
        ).fetchone()[0]

        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT round_id, announced_date, year, company_name, company_domain, country,
                       city, sector, founded_year, stage, amount_usd, amount_status,
                       lead_investor, investor_count, news_mentions, news_source,
                       news_url, news_excerpt, fliar_profile_url, dataset_source
                FROM historical_startup_funding
                WHERE {where_sql}
                ORDER BY {order_col} {order_dir}, round_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        ]

    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def get_company_profile(company_name: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Return full historical funding profile for a startup company and peer companies in its sector."""
    with db_session(db_path) as conn:
        rounds = [
            dict(r)
            for r in conn.execute(
                """
                SELECT *
                FROM historical_startup_funding
                WHERE LOWER(TRIM(company_name)) = LOWER(TRIM(?))
                ORDER BY announced_date DESC
                """,
                (company_name,),
            ).fetchall()
        ]
        if not rounds:
            return None

        primary = rounds[0]
        disclosed_vals = [r["amount_usd"] for r in rounds if r["amount_usd"] is not None]
        total_disclosed = sum(disclosed_vals) if disclosed_vals else None
        investors = sorted(
            {r["lead_investor"] for r in rounds if r.get("lead_investor")}
        )
        sector = primary.get("sector")
        peers: list[dict[str, Any]] = []
        if sector:
            peers = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT company_name, MAX(city) AS city, MAX(stage) AS latest_stage,
                           COUNT(*) AS rounds,
                           SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END) AS total_usd,
                           MAX(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS has_disclosed
                    FROM historical_startup_funding
                    WHERE sector = ? AND LOWER(TRIM(company_name)) != LOWER(TRIM(?))
                    GROUP BY LOWER(TRIM(company_name))
                    ORDER BY rounds DESC, total_usd DESC
                    LIMIT 8
                    """,
                    (sector, primary["company_name"]),
                ).fetchall()
            ]

    return {
        "company_name": primary["company_name"],
        "company_domain": primary.get("company_domain"),
        "country": primary.get("country"),
        "city": primary.get("city"),
        "sector": sector,
        "founded_year": primary.get("founded_year"),
        "fliar_profile_url": primary.get("fliar_profile_url"),
        "rounds_count": len(rounds),
        "disclosed_rounds_count": len(disclosed_vals),
        "total_disclosed_usd": total_disclosed,
        "investors": investors,
        "rounds": rounds,
        "peers": peers,
    }


def get_sector_benchmark(sector_query: str, city_query: str = "", db_path: Path | None = None) -> dict[str, Any]:
    """Retrieve real historical funding activity matching a sector and optional city."""
    with db_session(db_path) as conn:
        sector_like = f"%{sector_query.strip()}%" if sector_query.strip() else "%"
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT sector, COUNT(*) AS rounds,
                       COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                       SUM(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS disclosed_rounds,
                       COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd,
                       AVG(CASE WHEN amount_usd IS NOT NULL THEN amount_usd END) AS avg_usd
                FROM historical_startup_funding
                WHERE LOWER(COALESCE(sector, '')) LIKE LOWER(?)
                GROUP BY sector
                ORDER BY rounds DESC
                LIMIT 10
                """,
                (sector_like,),
            ).fetchall()
        ]

        city_rows: list[dict[str, Any]] = []
        if city_query.strip():
            city_like = f"%{city_query.strip()}%"
            city_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT city, COUNT(*) AS rounds,
                           COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                           COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                    FROM historical_startup_funding
                    WHERE LOWER(COALESCE(city, '')) LIKE LOWER(?)
                    GROUP BY city
                    ORDER BY rounds DESC
                    LIMIT 5
                    """,
                    (city_like,),
                ).fetchall()
            ]

        yearly_trend = [
            dict(r)
            for r in conn.execute(
                """
                SELECT year, COUNT(*) AS rounds,
                       COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE LOWER(COALESCE(sector, '')) LIKE LOWER(?) AND year IS NOT NULL
                GROUP BY year
                ORDER BY year ASC
                """,
                (sector_like,),
            ).fetchall()
        ]

        sample_companies = [
            dict(r)
            for r in conn.execute(
                """
                SELECT round_id, company_name, company_domain, city, sector, stage,
                       amount_usd, amount_status, lead_investor, announced_date,
                       news_source, news_url, fliar_profile_url
                FROM historical_startup_funding
                WHERE LOWER(COALESCE(sector, '')) LIKE LOWER(?)
                ORDER BY (amount_usd IS NULL) ASC, amount_usd DESC, announced_date DESC
                LIMIT 12
                """,
                (sector_like,),
            ).fetchall()
        ]

    return {
        "matching_sectors": rows,
        "matching_cities": city_rows,
        "yearly_trend": yearly_trend,
        "sample_companies": sample_companies,
    }


def find_dataset_competitors(
    sector: str = "", city: str = "", keyword: str = "", limit: int = 15, db_path: Path | None = None
) -> list[dict[str, Any]]:
    """Find historical Indian startups in the dataset matching sector, city, or keyword."""
    clauses = ["1=1"]
    params: list[Any] = []
    if sector.strip():
        clauses.append("LOWER(COALESCE(sector, '')) LIKE LOWER(?)")
        params.append(f"%{sector.strip()}%")
    if city.strip():
        clauses.append("LOWER(COALESCE(city, '')) LIKE LOWER(?)")
        params.append(f"%{city.strip()}%")
    if keyword.strip():
        kw = f"%{keyword.strip()}%"
        clauses.append("(LOWER(company_name) LIKE LOWER(?) OR LOWER(COALESCE(news_excerpt, '')) LIKE LOWER(?) OR LOWER(COALESCE(sector, '')) LIKE LOWER(?))")
        params.extend([kw, kw, kw])

    where_sql = " AND ".join(clauses)
    with db_session(db_path) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT round_id, company_name, company_domain, city, sector, founded_year,
                       stage, amount_usd, amount_status, lead_investor, announced_date,
                       news_source, news_url, news_excerpt, fliar_profile_url
                FROM historical_startup_funding
                WHERE {where_sql}
                ORDER BY (amount_usd IS NULL) ASC, amount_usd DESC, announced_date DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
        ]
    return rows


def get_funding_guidance_data(stage: str = "", sector: str = "", db_path: Path | None = None) -> dict[str, Any]:
    """Return historical stage examples and active lead investors from the dataset."""
    clauses = ["1=1"]
    params: list[Any] = []
    if stage.strip():
        clauses.append("LOWER(COALESCE(stage, '')) LIKE LOWER(?)")
        params.append(f"%{stage.strip()}%")
    if sector.strip():
        clauses.append("LOWER(COALESCE(sector, '')) LIKE LOWER(?)")
        params.append(f"%{sector.strip()}%")
    where_sql = " AND ".join(clauses)

    with db_session(db_path) as conn:
        examples = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT round_id, company_name, sector, city, stage, amount_usd,
                       amount_status, lead_investor, announced_date, news_url, fliar_profile_url
                FROM historical_startup_funding
                WHERE {where_sql}
                ORDER BY (amount_usd IS NULL) ASC, announced_date DESC
                LIMIT 15
                """,
                params,
            ).fetchall()
        ]
        investors = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT lead_investor, COUNT(*) AS rounds,
                       GROUP_CONCAT(DISTINCT sector) AS sectors,
                       COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE lead_investor IS NOT NULL AND TRIM(lead_investor) != '' AND {where_sql}
                GROUP BY lead_investor
                ORDER BY rounds DESC
                LIMIT 15
                """,
                params,
            ).fetchall()
        ]
        stage_summary = [
            dict(r)
            for r in conn.execute(
                """
                SELECT stage, COUNT(*) AS rounds,
                       SUM(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS disclosed_rounds,
                       AVG(CASE WHEN amount_usd IS NOT NULL THEN amount_usd END) AS avg_usd,
                       MIN(CASE WHEN amount_usd IS NOT NULL THEN amount_usd END) AS min_usd,
                       MAX(CASE WHEN amount_usd IS NOT NULL THEN amount_usd END) AS max_usd
                FROM historical_startup_funding
                WHERE stage IS NOT NULL AND TRIM(stage) != ''
                GROUP BY stage
                ORDER BY rounds DESC
                LIMIT 12
                """
            ).fetchall()
        ]

    return {
        "examples": examples,
        "investors": investors,
        "stage_summary": stage_summary,
    }


def get_location_activity(city_filter: str = "", db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return city-wise startup funding activity and top sectors per city."""
    with db_session(db_path) as conn:
        if city_filter.strip():
            rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT city, COUNT(*) AS rounds,
                           COUNT(DISTINCT LOWER(TRIM(company_name))) AS unique_companies,
                           SUM(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS disclosed_rounds,
                           COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                    FROM historical_startup_funding
                    WHERE city IS NOT NULL AND TRIM(city) != '' AND LOWER(city) LIKE LOWER(?)
                    GROUP BY city
                    ORDER BY rounds DESC
                    LIMIT 15
                    """,
                    (f"%{city_filter.strip()}%",),
                ).fetchall()
            ]
        else:
            rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT city, COUNT(*) AS rounds,
                           COUNT(DISTINCT LOWER(TRIM(company_name))) AS unique_companies,
                           SUM(CASE WHEN amount_usd IS NOT NULL THEN 1 ELSE 0 END) AS disclosed_rounds,
                           COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                    FROM historical_startup_funding
                    WHERE city IS NOT NULL AND TRIM(city) != ''
                    GROUP BY city
                    ORDER BY rounds DESC
                    LIMIT 15
                    """
                ).fetchall()
            ]

        for row in rows:
            top_sec = [
                r["sector"]
                for r in conn.execute(
                    """
                    SELECT sector, COUNT(*) AS c
                    FROM historical_startup_funding
                    WHERE city = ? AND sector IS NOT NULL AND TRIM(sector) != ''
                    GROUP BY sector
                    ORDER BY c DESC
                    LIMIT 3
                    """,
                    (row["city"],),
                ).fetchall()
            ]
            row["top_sectors"] = top_sec
    return rows


def format_usd(amount: float | None) -> str:
    """Format a USD funding amount cleanly, keeping None explicitly Undisclosed."""
    if amount is None:
        return "Undisclosed"
    if amount >= 1_000_000_000:
        return f"${amount / 1_000_000_000:.2f}B"
    if amount >= 1_000_000:
        return f"${amount / 1_000_000:.2f}M"
    if amount >= 1_000:
        return f"${amount / 1_000:.1f}K"
    return f"${amount:,.0f}"


def answer_dataset_question(
    question: str, startup_context: dict[str, Any] | None = None, db_path: Path | None = None
) -> dict[str, Any]:
    """Query the imported historical_startup_funding table directly to ground AI answers in real records."""
    q_low = question.lower().strip()
    facts: list[str] = []
    matched_records: list[dict[str, Any]] = []

    with db_session(db_path) as conn:
        # Check sectors & stages available dynamically
        all_sectors = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT sector FROM historical_startup_funding WHERE sector IS NOT NULL AND TRIM(sector) != ''"
            ).fetchall()
        ]
        all_stages = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT stage FROM historical_startup_funding WHERE stage IS NOT NULL AND TRIM(stage) != ''"
            ).fetchall()
        ]
        all_cities = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT city FROM historical_startup_funding WHERE city IS NOT NULL AND TRIM(city) != ''"
            ).fetchall()
        ]

        mentioned_sector = next((s for s in all_sectors if s.lower() in q_low), None)
        if not mentioned_sector:
            # Handle common synonym hints (e.g. automobile -> Automotive / Mobility / Auto)
            synonym_map = {
                "automobile": ["auto", "mobility", "vehicle", "transport", "ev"],
                "fintech": ["fintech", "finance", "payment", "banking"],
                "edtech": ["edtech", "education", "learning"],
                "healthtech": ["health", "med", "pharma", "clinic"],
                "ecommerce": ["e-commerce", "ecommerce", "retail", "marketplace"],
                "ai": ["artificial intelligence", "ai", "analytics", "software"],
            }
            for key, tokens in synonym_map.items():
                if key in q_low or any(re.search(rf"\b{re.escape(t)}\b", q_low) for t in tokens):
                    for s in all_sectors:
                        if any(t in s.lower() for t in tokens) or key in s.lower():
                            mentioned_sector = s
                            break
                    if mentioned_sector:
                        break

        mentioned_stage = next(
            (st for st in sorted(all_stages, key=len, reverse=True) if st.lower() in q_low),
            None,
        )
        mentioned_city = next(
            (c for c in sorted(all_cities, key=len, reverse=True) if c.lower() in q_low),
            None,
        )

        # Query 1: Most active sectors
        if ("sector" in q_low or "industry" in q_low or "industries" in q_low) and any(
            w in q_low for w in ["most", "top", "highest", "popular", "frequent"]
        ):
            top_sec = conn.execute(
                """
                SELECT sector, COUNT(*) AS rounds,
                       COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                       COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE sector IS NOT NULL AND TRIM(sector) != ''
                GROUP BY sector
                ORDER BY rounds DESC
                LIMIT 8
                """
            ).fetchall()
            facts.append(
                "Top sectors by recorded funding rounds in the dataset (2015-2026): "
                + "; ".join(
                    f"{r['sector']} ({r['rounds']} rounds across {r['companies']} companies, disclosed total {format_usd(r['total_usd'])})"
                    for r in top_sec
                )
            )

        # Query 2: Most active cities
        if ("city" in q_low or "cities" in q_low or "location" in q_low or "where" in q_low) and any(
            w in q_low for w in ["most", "top", "highest", "activity", "active"]
        ):
            top_cit = conn.execute(
                """
                SELECT city, COUNT(*) AS rounds,
                       COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies,
                       COALESCE(SUM(CASE WHEN amount_usd IS NOT NULL THEN amount_usd ELSE 0 END), 0) AS total_usd
                FROM historical_startup_funding
                WHERE city IS NOT NULL AND TRIM(city) != ''
                GROUP BY city
                ORDER BY rounds DESC
                LIMIT 8
                """
            ).fetchall()
            facts.append(
                "Top Indian cities by recorded funding activity: "
                + "; ".join(
                    f"{r['city']} ({r['rounds']} rounds, {r['companies']} unique companies, disclosed {format_usd(r['total_usd'])})"
                    for r in top_cit
                )
            )

        # Query 3: Most frequent lead investors
        if "investor" in q_low or "vc" in q_low or "angel" in q_low:
            top_inv = conn.execute(
                """
                SELECT lead_investor, COUNT(*) AS rounds,
                       COUNT(DISTINCT LOWER(TRIM(company_name))) AS companies
                FROM historical_startup_funding
                WHERE lead_investor IS NOT NULL AND TRIM(lead_investor) != ''
                GROUP BY lead_investor
                ORDER BY rounds DESC
                LIMIT 8
                """
            ).fetchall()
            facts.append(
                "Most frequently appearing lead investors in the dataset: "
                + "; ".join(
                    f"{r['lead_investor']} ({r['rounds']} recorded rounds across {r['companies']} startups)"
                    for r in top_inv
                )
            )

        # Query 4: Specific sector / stage / city / similar to startup idea
        clauses: list[str] = ["1=1"]
        params: list[Any] = []
        if mentioned_sector:
            clauses.append("LOWER(COALESCE(sector, '')) LIKE LOWER(?)")
            params.append(f"%{mentioned_sector}%")
        elif "similar" in q_low and startup_context and startup_context.get("industry"):
            ind = str(startup_context["industry"]).strip()
            clauses.append("(LOWER(COALESCE(sector, '')) LIKE LOWER(?) OR LOWER(COALESCE(news_excerpt, '')) LIKE LOWER(?))")
            params.extend([f"%{ind}%", f"%{ind}%"])
        elif "automobile" in q_low:
            clauses.append("(LOWER(COALESCE(sector, '')) LIKE '%auto%' OR LOWER(COALESCE(sector, '')) LIKE '%mobility%' OR LOWER(COALESCE(news_excerpt, '')) LIKE '%automobile%' OR LOWER(COALESCE(news_excerpt, '')) LIKE '%vehicle%')")

        if mentioned_stage:
            clauses.append("LOWER(COALESCE(stage, '')) = LOWER(?)")
            params.append(mentioned_stage)
        if mentioned_city:
            clauses.append("LOWER(COALESCE(city, '')) = LOWER(?)")
            params.append(mentioned_city)

        if len(clauses) > 1 or params:
            where_sql = " AND ".join(clauses)
            matched_records = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT round_id, company_name, sector, city, stage, amount_usd,
                           amount_status, lead_investor, announced_date, news_source, news_url, fliar_profile_url
                    FROM historical_startup_funding
                    WHERE {where_sql}
                    ORDER BY (amount_usd IS NULL) ASC, amount_usd DESC, announced_date DESC
                    LIMIT 10
                    """,
                    params,
                ).fetchall()
            ]
            total_matches = conn.execute(
                f"SELECT COUNT(*) FROM historical_startup_funding WHERE {where_sql}",
                params,
            ).fetchone()[0]
            if matched_records:
                facts.append(
                    f"Found {total_matches} matching funding rounds in the dataset. Top examples: "
                    + "; ".join(
                        f"{r['company_name']} ({r['sector'] or 'N/A'}, {r['city'] or 'N/A'}, {r['stage']}, {format_usd(r['amount_usd'])}, {r['announced_date']})"
                        for r in matched_records[:6]
                    )
                )
            else:
                facts.append(
                    "No matching records were found in the imported historical_startup_funding dataset for that exact filter."
                )

    return {
        "facts": facts,
        "matched_records": matched_records,
        "mentioned_sector": mentioned_sector,
        "mentioned_stage": mentioned_stage,
        "mentioned_city": mentioned_city,
    }
