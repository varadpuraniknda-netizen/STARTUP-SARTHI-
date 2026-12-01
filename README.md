# Startup Sarthi — Your Guide to Startup Success

A complete AI-powered startup guidance platform and Indian Startup Funding Research & Analytics system built with Python (Starlette + Uvicorn), SQLite (with included PostgreSQL/Supabase RLS schema), and a clean, responsive UI.

## Key Features
- **Public Website:** Home, About Us, Services, How It Works (10 steps), Configurable Pricing, Startup Resources, and Contact Us form.
- **Authentication & Onboarding:** Sign up, login, email verification, password reset, role-based access control, and an 8-question onboarding wizard.
- **Indian Startup Funding Research & Directory (5,006 Records):**
  - Imports `data/india_startup_funding_sample.csv` into `historical_startup_funding` preserving `NULL` for undisclosed amounts.
  - 6 live KPI cards + 8 interactive charts (funding by year, top sectors, top cities, funding stages, top startups, top lead investors, monthly timeline, founding years).
  - Searchable, filterable, sortable, paginated directory + detailed startup funding profile pages.
- **Startup Workspace Modules:**
  - Multi-project **My Startups** manager
  - **AI Idea Validator** (weighted 100-point rubric + 8 structured sections + comparison + disclaimer)
  - **AI Market Research** (grounded in dataset sector activity + sources)
  - **Competitor Analysis** (import real dataset peers + manual entries)
  - **17-Section Business Plan Generator** & **9-Block Lean Canvas**
  - **Financial Planner** (break-even, cash flow, 1-year & 3-year forecast charts)
  - **Funding & Government Schemes**, **Indian Legal Guidance**, **Location Finder**
  - **10-Stage Startup Roadmap** (Timeline & Kanban)
  - **Mentorship Directory**, **AI Assistant**, **Reports & PDF Export**, and **Protected Admin Panel**

## Quick Start
```bash
python run.py
```
Open `http://127.0.0.1:8000` in your browser.

### Optional Environment Configuration
Copy `.env.example` to `.env` to configure `SECRET_KEY` or an optional `OPENAI_API_KEY`. When `OPENAI_API_KEY` is blank, the platform runs its built-in **Dataset-Grounded Analytical Engine**.

### Running Tests
```bash
python -m unittest tests/test_platform.py -v
```
