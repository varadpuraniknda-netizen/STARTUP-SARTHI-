"""Authenticated API endpoints for all Startup Sarthi workspace modules."""

from __future__ import annotations

import json
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.database import db_session
from app.security import SESSION_COOKIE_NAME, check_rate_limit, get_current_user
from app.services.ai_engine import (
    generate_business_plan,
    generate_lean_canvas,
    generate_location_comparison,
    generate_roadmap_tasks,
    regenerate_business_plan_section,
    run_ai_assistant,
    run_idea_validation,
    run_market_research,
)
from app.services.pdf_export import generate_report_pdf_bytes


def _require_user(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    user = get_current_user(request)
    if not user:
        return None, JSONResponse({"error": "Authentication required."}, status_code=401)
    return user, None


def _get_owned_startup(conn, user_id: int, startup_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM startups WHERE id = ? AND user_id = ?",
        (startup_id, user_id),
    ).fetchone()
    return dict(row) if row else None


def _save_report_record(conn, user_id: int, startup_id: int, report_type: str, title: str, content: dict[str, Any]) -> int:
    prev = conn.execute(
        "SELECT COALESCE(MAX(version), 0) FROM reports WHERE user_id = ? AND startup_id = ? AND report_type = ?",
        (user_id, startup_id, report_type),
    ).fetchone()[0]
    cur = conn.execute(
        """
        INSERT INTO reports (user_id, startup_id, report_type, title, version, content_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, startup_id, report_type, title, prev + 1, json.dumps(content)),
    )
    return cur.lastrowid


# --- Startups CRUD ---
async def api_list_create_startups(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err

    if request.method == "GET":
        with db_session() as conn:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM startups WHERE user_id = ? ORDER BY updated_at DESC, id DESC",
                    (user["id"],),
                ).fetchall()
            ]
        return JSONResponse({"items": rows})

    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    name = str(data.get("name", "")).strip()
    industry = str(data.get("industry", "")).strip()
    desc = str(data.get("business_description", "")).strip()
    if len(name) < 2 or not industry or len(desc) < 10:
        return JSONResponse({"error": "Startup name, industry, and business description (10+ chars) are required."}, status_code=400)

    try:
        investment = float(data.get("estimated_investment") or 0)
    except (TypeError, ValueError):
        investment = 0.0

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO startups (
                user_id, name, industry, business_description, business_category,
                product_or_service, location, target_customers, estimated_investment,
                current_stage, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                name[:140],
                industry[:100],
                desc[:2000],
                str(data.get("business_category", "General")).strip()[:80],
                str(data.get("product_or_service", "Product & Service")).strip()[:80],
                str(data.get("location", "India")).strip()[:100],
                str(data.get("target_customers", "")).strip()[:300],
                investment,
                str(data.get("current_stage", "Just an idea")).strip()[:60],
                str(data.get("status", "Active")).strip()[:30],
            ),
        )
        new_id = cur.lastrowid
        row = dict(conn.execute("SELECT * FROM startups WHERE id = ?", (new_id,)).fetchone())
    return JSONResponse({"ok": True, "startup": row})


async def api_update_delete_startup(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    sid = int(request.path_params["startup_id"])

    if request.method == "DELETE":
        with db_session() as conn:
            cur = conn.execute("DELETE FROM startups WHERE id = ? AND user_id = ?", (sid, user["id"]))
            if cur.rowcount == 0:
                return JSONResponse({"error": "Startup not found."}, status_code=404)
        return JSONResponse({"ok": True})

    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    try:
        investment = float(data.get("estimated_investment") or 0)
    except (TypeError, ValueError):
        investment = 0.0

    with db_session() as conn:
        existing = _get_owned_startup(conn, user["id"], sid)
        if not existing:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        conn.execute(
            """
            UPDATE startups
            SET name = ?, industry = ?, business_description = ?, business_category = ?,
                product_or_service = ?, location = ?, target_customers = ?,
                estimated_investment = ?, current_stage = ?, status = ?,
                updated_at = datetime('now')
            WHERE id = ? AND user_id = ?
            """,
            (
                str(data.get("name", existing["name"])).strip()[:140],
                str(data.get("industry", existing["industry"])).strip()[:100],
                str(data.get("business_description", existing["business_description"])).strip()[:2000],
                str(data.get("business_category", existing["business_category"])).strip()[:80],
                str(data.get("product_or_service", existing["product_or_service"])).strip()[:80],
                str(data.get("location", existing["location"])).strip()[:100],
                str(data.get("target_customers", existing["target_customers"])).strip()[:300],
                investment,
                str(data.get("current_stage", existing["current_stage"])).strip()[:60],
                str(data.get("status", existing["status"])).strip()[:30],
                sid,
                user["id"],
            ),
        )
        updated = dict(conn.execute("SELECT * FROM startups WHERE id = ?", (sid,)).fetchone())
    return JSONResponse({"ok": True, "startup": updated})


# --- AI Idea Validator ---
async def api_validate_idea(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    if not check_rate_limit(request, f"ai:{user['id']}", max_requests=20, window_seconds=60):
        return JSONResponse({"error": "AI rate limit reached. Please wait a moment."}, status_code=429)

    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    required_fields = ["startup_name", "business_idea", "problem_solved", "proposed_solution", "industry", "target_customer"]
    missing = [f for f in required_fields if not str(data.get(f, "")).strip()]
    if missing:
        return JSONResponse({"error": f"Please complete required fields: {', '.join(missing)}"}, status_code=400)

    startup_id = data.get("startup_id")
    with db_session() as conn:
        if startup_id:
            st = _get_owned_startup(conn, user["id"], int(startup_id))
            if not st:
                return JSONResponse({"error": "Startup project not found."}, status_code=404)
        else:
            cur = conn.execute(
                """
                INSERT INTO startups (user_id, name, industry, business_description, product_or_service, location, target_customers, estimated_investment, current_stage)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user["id"],
                    str(data["startup_name"]).strip(),
                    str(data["industry"]).strip(),
                    str(data["business_idea"]).strip(),
                    str(data.get("product_service", "Product & Service")).strip(),
                    str(data.get("preferred_location", "India")).strip(),
                    str(data["target_customer"]).strip(),
                    float(data.get("estimated_investment") or 0),
                    str(data.get("business_stage", "Just an idea")).strip(),
                ),
            )
            startup_id = cur.lastrowid

    result = run_idea_validation(data)

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO idea_analyses (user_id, startup_id, overall_score, category_scores_json, analysis_json, input_snapshot_json, provider_mode)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                int(startup_id),
                result["overall_score"],
                json.dumps(result["category_scores"]),
                json.dumps(result["sections"]),
                json.dumps(data),
                result["provider_mode"],
            ),
        )
        analysis_id = cur.lastrowid
        report_id = _save_report_record(
            conn,
            user["id"],
            int(startup_id),
            "Idea Validation",
            f"Idea Validation — {data['startup_name']}",
            result,
        )

    return JSONResponse({"ok": True, "analysis_id": analysis_id, "report_id": report_id, "startup_id": startup_id, "result": result})


# --- Market Research ---
async def api_generate_market_research(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    startup_id = int(data.get("startup_id") or 0)
    industry = str(data.get("industry", "")).strip()
    if not startup_id or not industry:
        return JSONResponse({"error": "Please select a startup project and industry."}, status_code=400)

    with db_session() as conn:
        if not _get_owned_startup(conn, user["id"], startup_id):
            return JSONResponse({"error": "Startup not found."}, status_code=404)

    out = run_market_research(data)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO market_research (user_id, startup_id, country, state, city, industry, customer_segment, research_json, sources_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                startup_id,
                str(data.get("country", "India")).strip(),
                str(data.get("state", "")).strip(),
                str(data.get("city", "")).strip(),
                industry,
                str(data.get("customer_segment", "")).strip(),
                json.dumps(out["research"]),
                json.dumps(out["sources"]),
            ),
        )
        _save_report_record(
            conn,
            user["id"],
            startup_id,
            "Market Research",
            f"Market Research — {industry} ({data.get('city') or data.get('country', 'India')})",
            out,
        )
    return JSONResponse({"ok": True, "data": out})


# --- Competitor Analysis ---
async def api_competitors_crud(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    startup_id = int(data.get("startup_id") or 0)
    name = str(data.get("competitor_name", "")).strip()
    if not startup_id or not name:
        return JSONResponse({"error": "Startup project and competitor name are required."}, status_code=400)

    with db_session() as conn:
        if not _get_owned_startup(conn, user["id"], startup_id):
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        cur = conn.execute(
            """
            INSERT INTO competitors (
                user_id, startup_id, competitor_name, website, products_services,
                pricing, customer_segment, strengths, weaknesses, source_reference,
                dataset_round_id, is_verified_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                startup_id,
                name[:140],
                str(data.get("website", "")).strip()[:200],
                str(data.get("products_services", "")).strip()[:400],
                str(data.get("pricing", "")).strip()[:200],
                str(data.get("customer_segment", "")).strip()[:200],
                str(data.get("strengths", "")).strip()[:400],
                str(data.get("weaknesses", "")).strip()[:400],
                str(data.get("source_reference", "Manual user entry")).strip()[:300],
                data.get("dataset_round_id"),
                1 if data.get("is_verified_source") else 0,
            ),
        )
        row = dict(conn.execute("SELECT * FROM competitors WHERE id = ?", (cur.lastrowid,)).fetchone())
    return JSONResponse({"ok": True, "competitor": row})


async def api_competitor_delete(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    cid = int(request.path_params["competitor_id"])
    with db_session() as conn:
        cur = conn.execute("DELETE FROM competitors WHERE id = ? AND user_id = ?", (cid, user["id"]))
        if cur.rowcount == 0:
            return JSONResponse({"error": "Competitor not found."}, status_code=404)
    return JSONResponse({"ok": True})


# --- Business Plan ---
async def api_business_plan_generate(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    with db_session() as conn:
        st = _get_owned_startup(conn, user["id"], startup_id)
        if not st:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        sections = generate_business_plan(st)
        prev = conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM business_plans WHERE user_id = ? AND startup_id = ?",
            (user["id"], startup_id),
        ).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO business_plans (user_id, startup_id, title, sections_json, version) VALUES (?, ?, ?, ?, ?)",
            (user["id"], startup_id, f"{st['name']} — Business Plan", json.dumps(sections), prev + 1),
        )
        _save_report_record(conn, user["id"], startup_id, "Business Plan", f"Business Plan — {st['name']}", sections)
        plan = dict(conn.execute("SELECT * FROM business_plans WHERE id = ?", (cur.lastrowid,)).fetchone())
    plan["sections"] = sections
    return JSONResponse({"ok": True, "plan": plan})


async def api_business_plan_save(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    sections = data.get("sections") or {}
    with db_session() as conn:
        st = _get_owned_startup(conn, user["id"], startup_id)
        if not st:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        prev = conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM business_plans WHERE user_id = ? AND startup_id = ?",
            (user["id"], startup_id),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO business_plans (user_id, startup_id, title, sections_json, version) VALUES (?, ?, ?, ?, ?)",
            (user["id"], startup_id, f"{st['name']} — Business Plan", json.dumps(sections), prev + 1),
        )
        _save_report_record(conn, user["id"], startup_id, "Business Plan", f"Business Plan — {st['name']}", sections)
    return JSONResponse({"ok": True, "version": prev + 1})


async def api_business_plan_regen_section(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    section_key = str(data.get("section_key", ""))
    with db_session() as conn:
        st = _get_owned_startup(conn, user["id"], startup_id)
        if not st:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
    text = regenerate_business_plan_section(st, section_key)
    return JSONResponse({"ok": True, "section_key": section_key, "content": text})


# --- Lean Canvas ---
async def api_lean_canvas_generate(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    with db_session() as conn:
        st = _get_owned_startup(conn, user["id"], startup_id)
        if not st:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        canvas = generate_lean_canvas(st)
        count = conn.execute("SELECT COUNT(*) FROM lean_canvases WHERE startup_id = ? AND user_id = ?", (startup_id, user["id"])).fetchone()[0]
        vname = f"v{count + 1}"
        conn.execute(
            "INSERT INTO lean_canvases (user_id, startup_id, version_name, canvas_json) VALUES (?, ?, ?, ?)",
            (user["id"], startup_id, vname, json.dumps(canvas)),
        )
        _save_report_record(conn, user["id"], startup_id, "Lean Canvas", f"Lean Canvas ({vname}) — {st['name']}", canvas)
    return JSONResponse({"ok": True, "version_name": vname, "canvas": canvas})


async def api_lean_canvas_save(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    canvas = data.get("canvas") or {}
    version_name = str(data.get("version_name", "Custom Version")).strip() or "Custom Version"
    with db_session() as conn:
        st = _get_owned_startup(conn, user["id"], startup_id)
        if not st:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        conn.execute(
            "INSERT INTO lean_canvases (user_id, startup_id, version_name, canvas_json) VALUES (?, ?, ?, ?)",
            (user["id"], startup_id, version_name[:60], json.dumps(canvas)),
        )
        _save_report_record(conn, user["id"], startup_id, "Lean Canvas", f"Lean Canvas ({version_name}) — {st['name']}", canvas)
    return JSONResponse({"ok": True})


# --- Financial Planner ---
def compute_financials(inputs: dict[str, Any]) -> dict[str, Any]:
    """Deterministic unit-economics, break-even, 1-year and 3-year projections."""
    initial_inv = float(inputs.get("initial_investment") or 0)
    equipment = float(inputs.get("equipment_costs") or 0)
    rent = float(inputs.get("rent") or 0)
    salaries = float(inputs.get("employee_salaries") or 0)
    raw_material_total = float(inputs.get("raw_material_costs") or 0)
    marketing = float(inputs.get("marketing_costs") or 0)
    selling_price = float(inputs.get("selling_price") or 0)
    units_sold = float(inputs.get("expected_sales_volume") or 0)
    other = float(inputs.get("other_expenses") or 0)

    fixed_costs = rent + salaries + marketing + other
    variable_costs = raw_material_total
    variable_per_unit = (variable_costs / units_sold) if units_sold > 0 else 0.0
    monthly_revenue = selling_price * units_sold
    total_expenses = fixed_costs + variable_costs
    net_profit = monthly_revenue - total_expenses
    profit_margin = (net_profit / monthly_revenue * 100.0) if monthly_revenue > 0 else 0.0

    contribution = selling_price - variable_per_unit
    break_even_qty = (fixed_costs / contribution) if contribution > 0 else None

    # 12-month forecast (conservative ramp: 70% -> 115% of baseline volume)
    months_1y = []
    cum_cash = -(initial_inv + equipment)
    for m in range(1, 13):
        ramp = 0.70 + 0.04 * (m - 1)
        m_units = units_sold * ramp
        m_rev = selling_price * m_units
        m_var = variable_per_unit * m_units
        m_exp = fixed_costs + m_var
        m_prof = m_rev - m_exp
        cum_cash += m_prof
        months_1y.append({
            "month": f"M{m}",
            "revenue": round(m_rev, 2),
            "expenses": round(m_exp, 2),
            "profit": round(m_prof, 2),
            "cumulative_cash_flow": round(cum_cash, 2),
        })

    # 3-Year projection (conservative annual growth assumptions clearly marked as forecast)
    years_3y = []
    for yr, mult in [(1, 1.0), (2, 1.25), (3, 1.55)]:
        yr_rev = monthly_revenue * 12 * mult
        yr_var = variable_costs * 12 * mult
        yr_fix = fixed_costs * 12 * (1.0 + 0.1 * (yr - 1))
        yr_exp = yr_fix + yr_var
        years_3y.append({
            "year": f"Year {yr} (Forecast)",
            "revenue": round(yr_rev, 2),
            "expenses": round(yr_exp, 2),
            "profit": round(yr_rev - yr_exp, 2),
        })

    return {
        "monthly_revenue": round(monthly_revenue, 2),
        "fixed_costs": round(fixed_costs, 2),
        "variable_costs": round(variable_costs, 2),
        "variable_cost_per_unit": round(variable_per_unit, 2),
        "total_monthly_expenses": round(total_expenses, 2),
        "net_profit": round(net_profit, 2),
        "profit_margin_pct": round(profit_margin, 2),
        "break_even_quantity": round(break_even_qty, 1) if break_even_qty is not None else None,
        "upfront_capital": round(initial_inv + equipment, 2),
        "one_year_projections": months_1y,
        "three_year_projections": years_3y,
        "disclaimer": "Forecast figures are mathematical projections derived solely from your entered assumptions — never guaranteed returns.",
    }


async def api_financials_save(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    inputs = data.get("inputs") or data
    outputs = compute_financials(inputs)

    if startup_id:
        with db_session() as conn:
            st = _get_owned_startup(conn, user["id"], startup_id)
            if not st:
                return JSONResponse({"error": "Startup not found."}, status_code=404)
            model_name = str(data.get("model_name", "Financial Forecast")).strip() or "Financial Forecast"
            conn.execute(
                "INSERT INTO financial_models (user_id, startup_id, model_name, inputs_json, outputs_json) VALUES (?, ?, ?, ?, ?)",
                (user["id"], startup_id, model_name[:120], json.dumps(inputs), json.dumps(outputs)),
            )
            _save_report_record(
                conn,
                user["id"],
                startup_id,
                "Financial Model",
                f"{model_name} — {st['name']}",
                {"inputs": inputs, "outputs": outputs},
            )
    return JSONResponse({"ok": True, "outputs": outputs})


# --- Location Recommendation ---
async def api_location_compare(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    return JSONResponse({"ok": True, "comparison": generate_location_comparison(data)})


# --- Roadmap ---
async def api_roadmap_list_create(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    stage = str(data.get("stage", "Idea Development")).strip()
    title = str(data.get("title", "")).strip()
    if not startup_id or not title:
        return JSONResponse({"error": "Startup project and task title required."}, status_code=400)
    with db_session() as conn:
        if not _get_owned_startup(conn, user["id"], startup_id):
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        cur = conn.execute(
            """
            INSERT INTO roadmap_tasks (user_id, startup_id, stage, title, description, priority, due_date, reminder_enabled, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                startup_id,
                stage,
                title[:200],
                str(data.get("description", "")).strip()[:500],
                str(data.get("priority", "Medium")).strip(),
                data.get("due_date") or None,
                1 if data.get("reminder_enabled") else 0,
                str(data.get("notes", "")).strip()[:500],
            ),
        )
        task = dict(conn.execute("SELECT * FROM roadmap_tasks WHERE id = ?", (cur.lastrowid,)).fetchone())
    return JSONResponse({"ok": True, "task": task})


async def api_roadmap_generate(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    startup_id = int(data.get("startup_id") or 0)
    with db_session() as conn:
        st = _get_owned_startup(conn, user["id"], startup_id)
        if not st:
            return JSONResponse({"error": "Startup not found."}, status_code=404)
        tasks = generate_roadmap_tasks(st)
        for t in tasks:
            conn.execute(
                "INSERT INTO roadmap_tasks (user_id, startup_id, stage, title, description, priority) VALUES (?, ?, ?, ?, ?, ?)",
                (user["id"], startup_id, t["stage"], t["title"], t["description"], t["priority"]),
            )
    return JSONResponse({"ok": True, "created": len(tasks)})


async def api_roadmap_update_delete(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    tid = int(request.path_params["task_id"])
    with db_session() as conn:
        row = conn.execute("SELECT * FROM roadmap_tasks WHERE id = ? AND user_id = ?", (tid, user["id"])).fetchone()
        if not row:
            return JSONResponse({"error": "Task not found."}, status_code=404)
        if request.method == "DELETE":
            conn.execute("DELETE FROM roadmap_tasks WHERE id = ? AND user_id = ?", (tid, user["id"]))
            return JSONResponse({"ok": True})
        data = await request.json()
        completed = 1 if data.get("completed", row["completed"]) else 0
        conn.execute(
            """
            UPDATE roadmap_tasks
            SET title = ?, stage = ?, description = ?, priority = ?, due_date = ?,
                reminder_enabled = ?, completed = ?, notes = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = ?
            """,
            (
                str(data.get("title", row["title"])).strip()[:200],
                str(data.get("stage", row["stage"])).strip(),
                str(data.get("description", row["description"])).strip()[:500],
                str(data.get("priority", row["priority"])).strip(),
                data.get("due_date", row["due_date"]),
                1 if data.get("reminder_enabled", row["reminder_enabled"]) else 0,
                completed,
                str(data.get("notes", row["notes"])).strip()[:500],
                tid,
                user["id"],
            ),
        )
    return JSONResponse({"ok": True})


# --- Mentorship ---
async def api_mentor_request(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    mentor_id = int(data.get("mentor_id") or 0)
    topic = str(data.get("topic", "")).strip()
    message = str(data.get("message", "")).strip()
    startup_id = int(data["startup_id"]) if data.get("startup_id") else None
    if not mentor_id or len(topic) < 3 or len(message) < 10:
        return JSONResponse({"error": "Please select a mentor and include topic and message (10+ chars)."}, status_code=400)
    with db_session() as conn:
        m = conn.execute("SELECT id, name FROM mentors WHERE id = ?", (mentor_id,)).fetchone()
        if not m:
            return JSONResponse({"error": "Mentor not found."}, status_code=404)
        conn.execute(
            "INSERT INTO mentor_requests (user_id, mentor_id, startup_id, topic, message) VALUES (?, ?, ?, ?, ?)",
            (user["id"], mentor_id, startup_id, topic[:160], message[:1000]),
        )
    return JSONResponse({"ok": True, "message": "Consultation request submitted and tracked in your Mentorship dashboard."})


async def api_mentor_feedback(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    req_id = int(request.path_params["request_id"])
    data = await request.json()
    rating = int(data.get("rating") or 5)
    comment = str(data.get("comment", "")).strip()
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE mentor_requests SET feedback_rating = ?, feedback_comment = ?, updated_at = datetime('now') WHERE id = ? AND user_id = ?",
            (max(1, min(5, rating)), comment[:500], req_id, user["id"]),
        )
        if cur.rowcount == 0:
            return JSONResponse({"error": "Request not found."}, status_code=404)
    return JSONResponse({"ok": True})


# --- AI Assistant ---
async def api_assistant_chat(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    if not check_rate_limit(request, f"chat:{user['id']}", max_requests=30, window_seconds=60):
        return JSONResponse({"error": "Rate limit exceeded."}, status_code=429)
    data = await request.json()
    question = str(data.get("question", "")).strip()
    startup_id = int(data["startup_id"]) if data.get("startup_id") else None
    if not question:
        return JSONResponse({"error": "Please enter a question."}, status_code=400)

    startup = None
    history: list[dict[str, Any]] = []
    with db_session() as conn:
        if startup_id:
            startup = _get_owned_startup(conn, user["id"], startup_id)
        history = [
            dict(r)
            for r in conn.execute(
                "SELECT role, message FROM conversations WHERE user_id = ? ORDER BY id DESC LIMIT 6",
                (user["id"],),
            ).fetchall()
        ]
        history.reverse()

    ai_res = run_ai_assistant(question, user_profile=user, startup=startup, history=history)

    with db_session() as conn:
        conn.execute(
            "INSERT INTO conversations (user_id, startup_id, role, message) VALUES (?, ?, 'user', ?)",
            (user["id"], startup_id, question[:2000]),
        )
        conn.execute(
            "INSERT INTO conversations (user_id, startup_id, role, message, context_meta_json) VALUES (?, ?, 'assistant', ?, ?)",
            (
                user["id"],
                startup_id,
                ai_res["reply"],
                json.dumps({"recommended_modules": ai_res["recommended_modules"], "matched_records": ai_res["matched_records"][:5]}),
            ),
        )
    return JSONResponse({"ok": True, "response": ai_res})


async def api_assistant_clear(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    with db_session() as conn:
        conn.execute("DELETE FROM conversations WHERE user_id = ?", (user["id"],))
    return JSONResponse({"ok": True})


# --- Reports & PDF Export ---
async def api_report_manage(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    rid = int(request.path_params["report_id"])
    with db_session() as conn:
        row = conn.execute("SELECT * FROM reports WHERE id = ? AND user_id = ?", (rid, user["id"])).fetchone()
        if not row:
            return JSONResponse({"error": "Report not found."}, status_code=404)
        if request.method == "GET":
            d = dict(row)
            d["content"] = json.loads(d["content_json"])
            return JSONResponse(d)
        if request.method == "DELETE":
            conn.execute("DELETE FROM reports WHERE id = ? AND user_id = ?", (rid, user["id"]))
            return JSONResponse({"ok": True})
        data = await request.json()
        title = str(data.get("title", "")).strip()
        if not title:
            return JSONResponse({"error": "Title cannot be empty."}, status_code=400)
        conn.execute(
            "UPDATE reports SET title = ?, updated_at = datetime('now') WHERE id = ? AND user_id = ?",
            (title[:160], rid, user["id"]),
        )
    return JSONResponse({"ok": True})


async def api_report_pdf(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    rid = int(request.path_params["report_id"])
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT r.*, s.name AS startup_name
            FROM reports r
            JOIN startups s ON s.id = r.startup_id
            WHERE r.id = ? AND r.user_id = ?
            """,
            (rid, user["id"]),
        ).fetchone()
        if not row:
            return JSONResponse({"error": "Report not found."}, status_code=404)
    pdf_bytes = generate_report_pdf_bytes(dict(row), startup_name=row["startup_name"])
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in row["title"])[:60]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'},
    )


# --- Settings & Feedback ---
async def api_settings_profile(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    with db_session() as conn:
        conn.execute(
            """
            UPDATE profiles
            SET full_name = ?, education_background = ?, persona = ?, startup_stage = ?,
                preferred_industry = ?, preferred_location = ?, estimated_budget = ?,
                business_goals = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                str(data.get("full_name", user["full_name"])).strip()[:120],
                str(data.get("education_background", "")).strip()[:200],
                str(data.get("persona", "")).strip()[:80],
                str(data.get("startup_stage", "")).strip()[:80],
                str(data.get("preferred_industry", "")).strip()[:120],
                str(data.get("preferred_location", "")).strip()[:120],
                str(data.get("estimated_budget", "")).strip()[:80],
                str(data.get("business_goals", "")).strip()[:500],
                user["id"],
            ),
        )
    return JSONResponse({"ok": True})


async def api_settings_subscription(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    slug = str(data.get("plan_slug", "free")).strip()
    with db_session() as conn:
        plan = conn.execute("SELECT * FROM pricing_plans WHERE slug = ?", (slug,)).fetchone()
        if not plan:
            return JSONResponse({"error": "Plan not found."}, status_code=404)
        conn.execute("UPDATE subscriptions SET status = 'cancelled' WHERE user_id = ? AND status = 'active'", (user["id"],))
        conn.execute(
            "INSERT INTO subscriptions (user_id, plan_slug, status, amount_inr) VALUES (?, ?, 'active', ?)",
            (user["id"], slug, plan["price_inr"]),
        )
    return JSONResponse({"ok": True, "plan_name": plan["name"]})


async def api_delete_account(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    if user["role"] == "admin":
        return JSONResponse({"error": "Admin accounts cannot be self-deleted from settings."}, status_code=400)
    with db_session() as conn:
        conn.execute("DELETE FROM profiles WHERE id = ?", (user["id"],))
    resp = JSONResponse({"ok": True, "redirect": "/"})
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


async def api_notifications_read(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    with db_session() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
    return JSONResponse({"ok": True})


async def api_submit_feedback(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    data = await request.json()
    comment = str(data.get("comment", "")).strip()
    if len(comment) < 5:
        return JSONResponse({"error": "Please enter feedback (5+ chars)."}, status_code=400)
    with db_session() as conn:
        conn.execute(
            "INSERT INTO feedback (user_id, module, rating, comment) VALUES (?, ?, ?, ?)",
            (user["id"], str(data.get("module", "General")).strip()[:80], int(data.get("rating") or 5), comment[:1000]),
        )
    return JSONResponse({"ok": True})


api_module_routes = [
    Route("/api/startups", api_list_create_startups, methods=["GET", "POST"]),
    Route("/api/startups/{startup_id:int}", api_update_delete_startup, methods=["PUT", "DELETE"]),
    Route("/api/validator/analyze", api_validate_idea, methods=["POST"]),
    Route("/api/market-research/generate", api_generate_market_research, methods=["POST"]),
    Route("/api/competitors", api_competitors_crud, methods=["POST"]),
    Route("/api/competitors/{competitor_id:int}", api_competitor_delete, methods=["DELETE"]),
    Route("/api/business-plan/generate", api_business_plan_generate, methods=["POST"]),
    Route("/api/business-plan/save", api_business_plan_save, methods=["POST"]),
    Route("/api/business-plan/regenerate-section", api_business_plan_regen_section, methods=["POST"]),
    Route("/api/lean-canvas/generate", api_lean_canvas_generate, methods=["POST"]),
    Route("/api/lean-canvas/save", api_lean_canvas_save, methods=["POST"]),
    Route("/api/financials/save", api_financials_save, methods=["POST"]),
    Route("/api/location/compare", api_location_compare, methods=["POST"]),
    Route("/api/roadmap", api_roadmap_list_create, methods=["POST"]),
    Route("/api/roadmap/generate", api_roadmap_generate, methods=["POST"]),
    Route("/api/roadmap/{task_id:int}", api_roadmap_update_delete, methods=["PUT", "DELETE"]),
    Route("/api/mentors/request", api_mentor_request, methods=["POST"]),
    Route("/api/mentors/request/{request_id:int}/feedback", api_mentor_feedback, methods=["POST"]),
    Route("/api/assistant/chat", api_assistant_chat, methods=["POST"]),
    Route("/api/assistant/clear", api_assistant_clear, methods=["POST"]),
    Route("/api/reports/{report_id:int}", api_report_manage, methods=["GET", "PUT", "DELETE"]),
    Route("/api/reports/{report_id:int}/pdf", api_report_pdf, methods=["GET"]),
    Route("/api/settings/profile", api_settings_profile, methods=["PUT"]),
    Route("/api/settings/subscription", api_settings_subscription, methods=["POST"]),
    Route("/api/settings/account", api_delete_account, methods=["DELETE"]),
    Route("/api/settings/notifications/read", api_notifications_read, methods=["POST"]),
    Route("/api/feedback", api_submit_feedback, methods=["POST"]),
]
