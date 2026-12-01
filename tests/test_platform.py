"""End-to-end verification tests for Startup Sarthi and the 5,006-record Indian Startup Funding dataset."""

from __future__ import annotations

import asyncio
import http.cookies
import json
import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode

# Use an isolated temporary SQLite DB for tests so dev DB stays untouched
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(_TMP_DIR.name) / "test_startupsarthi.db")

from app.database import db_session  # noqa: E402
from app.main import app, bootstrap_application  # noqa: E402
from app.services.funding_analytics import (  # noqa: E402
    answer_dataset_question,
    get_company_profile,
    get_dataset_overview,
    search_funding_directory,
)
from app.routes.api_modules import compute_financials  # noqa: E402


class ASGIClient:
    """Minimal dependency-free ASGI test client with cookie jar support."""

    def __init__(self, asgi_app):
        self.app = asgi_app
        self.cookies: dict[str, str] = {}

    async def _request(self, method: str, path: str, json_body=None, params: dict | None = None):
        raw_path, _, query = path.partition("?")
        if params:
            q_extra = urlencode({k: v for k, v in params.items() if v is not None})
            query = f"{query}&{q_extra}".strip("&")

        body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else b""
        headers = [(b"host", b"testserver")]
        if json_body is not None:
            headers.append((b"content-type", b"application/json"))
        if self.cookies:
            cookie_hdr = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            headers.append((b"cookie", cookie_hdr.encode("latin-1")))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": raw_path,
            "raw_path": raw_path.encode("utf-8"),
            "query_string": query.encode("utf-8"),
            "headers": headers,
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 80),
        }

        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        status_code = 500
        resp_headers: list[tuple[bytes, bytes]] = []
        resp_chunks: list[bytes] = []

        async def send(message):
            nonlocal status_code, resp_headers
            if message["type"] == "http.response.start":
                status_code = message["status"]
                resp_headers = message.get("headers", [])
            elif message["type"] == "http.response.body":
                resp_chunks.append(message.get("body", b""))

        await self.app(scope, receive, send)

        for k, v in resp_headers:
            if k.lower() == b"set-cookie":
                jar = http.cookies.SimpleCookie()
                jar.load(v.decode("latin-1"))
                for cname, morsel in jar.items():
                    if morsel["max-age"] == "0":
                        self.cookies.pop(cname, None)
                    else:
                        self.cookies[cname] = morsel.value

        raw_body = b"".join(resp_chunks)
        return status_code, dict((k.decode().lower(), v.decode("latin-1")) for k, v in resp_headers), raw_body

    def get(self, path: str, params: dict | None = None):
        return asyncio.run(self._request("GET", path, params=params))

    def post(self, path: str, json_body=None):
        return asyncio.run(self._request("POST", path, json_body=json_body))

    def put(self, path: str, json_body=None):
        return asyncio.run(self._request("PUT", path, json_body=json_body))

    def delete(self, path: str):
        return asyncio.run(self._request("DELETE", path))


class StartupSarthiTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        bootstrap_application()

    def test_01_dataset_import_and_null_handling(self) -> None:
        overview = get_dataset_overview()
        kpis = overview["kpis"]
        self.assertEqual(kpis["total_records"], 5006)
        self.assertEqual(kpis["disclosed_rounds"] + kpis["undisclosed_rounds"], 5006)
        self.assertEqual(kpis["undisclosed_rounds"], 975)
        self.assertGreater(kpis["unique_companies"], 1000)
        self.assertGreater(kpis["total_disclosed_usd"], 0)
        self.assertGreater(kpis["unique_sectors"], 10)
        self.assertGreater(kpis["unique_cities"], 10)
        self.assertGreater(kpis["unique_stages"], 5)

        charts = overview["charts"]
        self.assertEqual(len(charts["top_sectors"]), 10)
        self.assertEqual(len(charts["top_cities"]), 10)
        self.assertEqual(len(charts["top_startups"]), 10)
        self.assertEqual(len(charts["top_investors"]), 10)
        self.assertGreater(len(charts["funding_by_year"]), 5)
        self.assertGreater(len(charts["activity_over_time"]), 20)
        self.assertGreater(len(charts["founding_year_distribution"]), 10)

    def test_02_directory_search_filters_and_profile(self) -> None:
        res = search_funding_directory(q="Flipkart", disclosure="disclosed", sort_by="amount_usd", sort_dir="desc")
        self.assertGreater(res["total"], 0)
        self.assertTrue(all(r["amount_usd"] is not None for r in res["items"]))

        undisclosed = search_funding_directory(disclosure="undisclosed", page_size=10)
        self.assertEqual(undisclosed["total"], 975)
        self.assertTrue(all(r["amount_usd"] is None for r in undisclosed["items"]))

        profile = get_company_profile("Flipkart")
        self.assertIsNotNone(profile)
        self.assertGreater(profile["rounds_count"], 0)

    def test_03_dataset_ai_assistant_grounding(self) -> None:
        ans_sec = answer_dataset_question("Which sectors have the most recorded funding activity?")
        self.assertTrue(len(ans_sec["facts"]) >= 1)
        ans_auto = answer_dataset_question("Show startups in the automobile sector")
        self.assertTrue(len(ans_auto["facts"]) >= 1)
        ans_series_a = answer_dataset_question("Which startups received Series A funding?")
        self.assertGreater(len(ans_series_a["matched_records"]), 0)
        ans_cities = answer_dataset_question("Which cities have the highest startup activity?")
        self.assertTrue(len(ans_cities["facts"]) >= 1)
        ans_inv = answer_dataset_question("Which investors appear most frequently in this dataset?")
        self.assertTrue(len(ans_inv["facts"]) >= 1)

    def test_04_financial_calculator_math(self) -> None:
        out = compute_financials(
            {
                "initial_investment": 100000,
                "equipment_costs": 50000,
                "rent": 20000,
                "employee_salaries": 30000,
                "raw_material_costs": 40000,
                "marketing_costs": 10000,
                "other_expenses": 0,
                "selling_price": 1000,
                "expected_sales_volume": 100,
            }
        )
        # Fixed = 60,000, Var = 40,000 (400/unit), Price = 1000 => BE = 60000 / 600 = 100 units
        self.assertEqual(out["monthly_revenue"], 100000.0)
        self.assertEqual(out["fixed_costs"], 60000.0)
        self.assertEqual(out["variable_costs"], 40000.0)
        self.assertEqual(out["net_profit"], 0.0)
        self.assertEqual(out["break_even_quantity"], 100.0)
        self.assertEqual(len(out["one_year_projections"]), 12)
        self.assertEqual(len(out["three_year_projections"]), 3)

    def test_05_public_auth_workspace_rbac_and_pdf(self) -> None:
        c = ASGIClient(app)

        # Public pages
        for route in ["/", "/about", "/services", "/how-it-works", "/pricing", "/resources", "/contact"]:
            code, _, body = c.get(route)
            self.assertEqual(code, 200, f"Public route {route} failed")
            self.assertIn(b"STARTUP SARTHI", body)

        # Contact form submission
        code, _, body = c.post(
            "/api/contact",
            {"name": "Test User", "email": "test@example.com", "subject": "Partnership", "message": "Interested in E-cell program."},
        )
        self.assertEqual(code, 200)

        # Signup User A
        code, _, raw = c.post(
            "/api/auth/signup",
            {"full_name": "Founder Alpha", "email": "alpha@example.com", "password": "StrongPassword123"},
        )
        self.assertEqual(code, 200)
        signup_res = json.loads(raw)
        self.assertIn("/auth/verify?token=", signup_res["verification_url"])

        # Verify email
        code, _, body = c.get(signup_res["verification_url"])
        self.assertEqual(code, 200)
        self.assertIn(b"verified successfully", body)

        # Onboarding
        code, _, _ = c.post(
            "/api/onboarding",
            {
                "full_name": "Founder Alpha",
                "education_background": "B.Tech",
                "persona": "Student",
                "startup_stage": "Planning stage",
                "preferred_industry": "FinTech",
                "preferred_location": "Bengaluru",
                "estimated_budget": "₹2L - ₹5L",
                "business_goals": "Launch MVP",
            },
        )
        self.assertEqual(code, 200)

        # Ordinary user must be blocked from Admin API (403) and redirected from /admin (302)
        code, _, _ = c.put("/api/admin/pricing/1", {"name": "Hack", "price_inr": 1, "billing_cycle": "mo", "description": "x"})
        self.assertEqual(code, 403)
        code, _, _ = c.get("/admin")
        self.assertEqual(code, 302)

        # Create Startup
        code, _, raw = c.post(
            "/api/startups",
            {
                "name": "FinEase Campus",
                "industry": "FinTech",
                "business_description": "Micro-budgeting and student fee planning tool for college students across India.",
                "location": "Bengaluru",
                "target_customers": "College students",
                "estimated_investment": 300000,
            },
        )
        self.assertEqual(code, 200)
        startup_id = json.loads(raw)["startup"]["id"]

        # Run AI Idea Validator
        code, _, raw = c.post(
            "/api/validator/analyze",
            {
                "startup_id": startup_id,
                "startup_name": "FinEase Campus",
                "business_idea": "Micro-budgeting and fee planning app for Indian college students.",
                "problem_solved": "Students struggle with irregular hostel and tuition budgeting across semesters.",
                "proposed_solution": "Automated UPI expense tagging and goal-based campus savings jars.",
                "industry": "FinTech",
                "product_service": "Mobile App",
                "target_customer": "Undergraduate students in Tier-1 and Tier-2 Indian colleges",
                "preferred_location": "Bengaluru",
                "estimated_investment": 300000,
                "business_stage": "Planning stage",
            },
        )
        self.assertEqual(code, 200)
        val_res = json.loads(raw)
        self.assertTrue(0 <= val_res["result"]["overall_score"] <= 100)
        report_id = val_res["report_id"]

        # Download genuine PDF bytes
        code, hdrs, pdf_bytes = c.get(f"/api/reports/{report_id}/pdf")
        self.assertEqual(code, 200)
        self.assertEqual(hdrs.get("content-type"), "application/pdf")
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

        # Check all authenticated dashboard pages load 200
        for app_route in [
            "/app",
            "/app/startups",
            "/app/research",
            "/app/directory",
            "/app/directory/Flipkart",
            "/app/validator",
            "/app/market-research",
            "/app/competitors",
            "/app/business-plan",
            "/app/lean-canvas",
            "/app/financials",
            "/app/funding",
            "/app/legal",
            "/app/location",
            "/app/roadmap",
            "/app/mentorship",
            "/app/assistant",
            "/app/reports",
            "/app/settings",
        ]:
            code, _, _ = c.get(app_route)
            self.assertEqual(code, 200, f"Dashboard route {app_route} failed")

        # User B ownership isolation (RLS check)
        c2 = ASGIClient(app)
        c2.post("/api/auth/signup", {"full_name": "User Beta", "email": "beta@example.com", "password": "StrongPassword123"})
        code, _, _ = c2.delete(f"/api/startups/{startup_id}")
        self.assertEqual(code, 404)
        code, _, _ = c2.get(f"/api/reports/{report_id}/pdf")
        self.assertEqual(code, 404)

        # Admin login & configurable pricing update
        admin_client = ASGIClient(app)
        code, _, _ = admin_client.post("/api/auth/demo-login", {"role": "admin"})
        self.assertEqual(code, 200)
        code, _, _ = admin_client.get("/admin")
        self.assertEqual(code, 200)
        code, _, _ = admin_client.put(
            "/api/admin/pricing/2",
            {"name": "Premium Subscription", "price_inr": 999, "billing_cycle": "per month", "description": "Full access"},
        )
        self.assertEqual(code, 200)


if __name__ == "__main__":
    unittest.main()
