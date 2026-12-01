"""AI-powered startup guidance engine with optional OpenAI provider and dataset-grounded fallback."""

from __future__ import annotations

import json
import textwrap
from datetime import date
from pathlib import Path
from typing import Any

import requests

from app.config import IDEA_VALIDATION_WEIGHTS, OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
from app.services.funding_analytics import (
    answer_dataset_question,
    find_dataset_competitors,
    format_usd,
    get_location_activity,
    get_sector_benchmark,
)


def _call_openai_json(system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
    """Call an OpenAI-compatible chat completions API requesting structured JSON output."""
    if not OPENAI_API_KEY:
        return None
    try:
        resp = requests.post(
            f"{OPENAI_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": OPENAI_MODEL,
                "temperature": 0.35,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=25,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        return None
    return None


def _score_text_richness(text: str, min_good_len: int = 60) -> float:
    cleaned = (text or "").strip()
    if not cleaned:
        return 0.25
    ratio = min(1.0, len(cleaned) / float(min_good_len))
    return 0.45 + 0.50 * ratio


def run_idea_validation(
    payload: dict[str, Any],
    weights: dict[str, int] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Generate a structured 8-section Startup Idea Validation report with weighted scores."""
    w = weights or IDEA_VALIDATION_WEIGHTS
    startup_name = payload.get("startup_name", "").strip()
    idea = payload.get("business_idea", "").strip()
    problem = payload.get("problem_solved", "").strip()
    solution = payload.get("proposed_solution", "").strip()
    industry = payload.get("industry", "").strip()
    product_service = payload.get("product_service", "").strip()
    target_customer = payload.get("target_customer", "").strip()
    location = payload.get("preferred_location", "India").strip()
    investment_raw = payload.get("estimated_investment", 0)
    stage = payload.get("business_stage", "Just an idea").strip()

    try:
        investment_num = float(investment_raw or 0)
    except (TypeError, ValueError):
        investment_num = 0.0

    # Ground market evidence & competitors in the real historical dataset
    benchmark = get_sector_benchmark(industry, location, db_path=db_path)
    dataset_comps = find_dataset_competitors(sector=industry, city="", keyword="", limit=5, db_path=db_path)

    # Compute transparent, rubric-driven category scores (0-100 scale per category)
    prob_raw = round(_score_text_richness(problem, 80) * 100)
    cust_raw = round(_score_text_richness(target_customer, 60) * 100)
    mkt_bonus = 18 if benchmark["matching_sectors"] else 0
    mkt_raw = min(92, round(52 + mkt_bonus + (_score_text_richness(idea, 80) * 20)))
    diff_raw = round(_score_text_richness(solution, 80) * 90)
    fin_raw = 76 if investment_num > 0 else 48
    exec_stage_map = {
        "Already launched": 88,
        "MVP development": 78,
        "Planning stage": 68,
        "Research stage": 58,
        "Just an idea": 50,
    }
    exec_raw = exec_stage_map.get(stage, 58)

    category_scores = {
        "problem_clarity": {
            "label": "Problem Clarity",
            "weight": w["problem_clarity"],
            "score": prob_raw,
            "explanation": (
                "Clear problem articulation helps anchor customer interviews."
                if len(problem) >= 60
                else "Problem statement is brief; clarify frequency, urgency, and current workaround cost."
            ),
        },
        "customer_definition": {
            "label": "Customer Definition",
            "weight": w["customer_definition"],
            "score": cust_raw,
            "explanation": (
                "Target customer group is named; narrow down to an initial beachhead segment."
                if len(target_customer) >= 40
                else "Customer segment is broad; specify buyer role, age/income tier, or B2B company size."
            ),
        },
        "market_evidence": {
            "label": "Market Evidence",
            "weight": w["market_evidence"],
            "score": mkt_raw,
            "explanation": (
                f"Historical dataset records {benchmark['matching_sectors'][0]['rounds']} funding rounds in '{benchmark['matching_sectors'][0]['sector']}' (historical activity does not guarantee demand)."
                if benchmark["matching_sectors"]
                else "Limited exact sector match in the historical funding dataset; primary customer interviews are essential."
            ),
        },
        "competitive_differentiation": {
            "label": "Competitive Differentiation",
            "weight": w["competitive_differentiation"],
            "score": diff_raw,
            "explanation": (
                "Proposed solution details provided; validate why users would switch from existing alternatives."
                if len(solution) >= 60
                else "Differentiation is lightly detailed; clarify speed, cost, or UX edge over status quo."
            ),
        },
        "financial_feasibility": {
            "label": "Financial Feasibility",
            "weight": w["financial_feasibility"],
            "score": fin_raw,
            "explanation": (
                f"Initial budget estimate (₹{investment_num:,.0f}) is specified; stress-test unit economics in Financial Planner."
                if investment_num > 0
                else "Estimated investment is ₹0 or missing; model fixed costs, variable costs, and break-even units."
            ),
        },
        "execution_readiness": {
            "label": "Execution Readiness",
            "weight": w["execution_readiness"],
            "score": exec_raw,
            "explanation": f"Current stage '{stage}' reflects baseline readiness; break the next 90 days into measurable milestones.",
        },
    }

    overall_score = round(
        sum(item["score"] * (item["weight"] / 100.0) for item in category_scores.values())
    )

    # Check if OpenAI provider is configured for richer narrative synthesis
    provider_mode = "dataset-grounded"
    ai_sections: dict[str, Any] | None = None
    if OPENAI_API_KEY:
        dataset_summary = {
            "matching_sectors": benchmark["matching_sectors"][:3],
            "sample_historical_companies": [
                {
                    "company_name": c["company_name"],
                    "sector": c["sector"],
                    "city": c["city"],
                    "stage": c["stage"],
                    "amount_usd": c["amount_usd"],
                }
                for c in dataset_comps
            ],
        }
        sys_prompt = (
            "You are Startup Sarthi, a beginner-friendly Indian startup advisor. "
            "Return ONLY valid JSON with keys: idea_overview, customer_analysis, market_analysis, "
            "competitor_analysis, business_feasibility, swot, risk_analysis, recommendation, follow_up_questions. "
            "Never fabricate statistics or guarantee success. Clearly label estimates."
        )
        usr_prompt = json.dumps({"startup_input": payload, "historical_dataset_context": dataset_summary})
        ai_sections = _call_openai_json(sys_prompt, usr_prompt)
        if ai_sections:
            provider_mode = f"openai:{OPENAI_MODEL}"

    if not ai_sections:
        sector_fact = (
            f"In the imported Indian Startup Funding dataset (2015-2026), '{benchmark['matching_sectors'][0]['sector']}' has {benchmark['matching_sectors'][0]['rounds']} recorded rounds across {benchmark['matching_sectors'][0]['companies']} companies (total disclosed: {format_usd(benchmark['matching_sectors'][0]['total_usd'])})."
            if benchmark["matching_sectors"]
            else f"No exact sector match for '{industry}' was found in the historical funding dataset; treat market sizing as an initial assumption requiring primary customer research."
        )
        city_fact = (
            f"'{benchmark['matching_cities'][0]['city']}' accounts for {benchmark['matching_cities'][0]['rounds']} recorded rounds in the dataset."
            if benchmark["matching_cities"]
            else f"Verify local customer density and supplier access in {location} via field interviews."
        )

        comp_list = [
            {
                "name": c["company_name"],
                "products": f"{c.get('sector') or industry} offering ({c.get('company_domain') or 'domain N/A'})",
                "strengths": f"Historical institutional backing ({c.get('stage') or 'Undisclosed stage'}, {format_usd(c.get('amount_usd'))})",
                "weaknesses": "Historical round only; current pricing and product gaps must be checked live.",
                "differentiation_opportunity": f"Serve underserved segments in {location} or focus specifically on {target_customer or 'niche early adopters'}.",
                "source_url": c.get("fliar_profile_url") or c.get("news_url") or "",
            }
            for c in dataset_comps
        ]
        if not comp_list:
            comp_list = [
                {
                    "name": "Status Quo / Manual Workarounds (Assumption)",
                    "products": "Spreadsheets, WhatsApp groups, or local offline alternatives",
                    "strengths": "Zero learning curve and zero upfront software cost",
                    "weaknesses": "Fragmented tracking, manual errors, and slow turnaround",
                    "differentiation_opportunity": f"Offer a focused workflow tailored to {target_customer or 'your target segment'}.",
                    "source_url": "",
                }
            ]

        missing_prompts: list[str] = []
        if len(problem) < 40:
            missing_prompts.append("How often does your target customer face this problem, and how much time or money do they lose because of it?")
        if investment_num <= 0:
            missing_prompts.append("What is your realistic initial budget (in ₹) for the first 3-6 months?")
        if not missing_prompts:
            missing_prompts.append("Have you spoken to at least 10 target customers to test willingness to pay?")
            missing_prompts.append("What is the single measurable metric you will test in the next 30 days?")

        ai_sections = {
            "idea_overview": {
                "idea_summary": f"{startup_name} proposes a {product_service.lower()} in {industry} based in {location}: {idea}",
                "business_description": idea,
                "problem": problem,
                "proposed_solution": solution,
            },
            "customer_analysis": {
                "primary_segment": target_customer or f"Early adopters in {location} within {industry}",
                "secondary_segment": f"Adjacent SMEs, student clubs, or institutions in {industry} (Assumption — validate via interviews)",
                "customer_needs": "Affordable, reliable, easy-to-adopt solution that saves time or lowers cost compared to current workarounds.",
                "customer_pain_points": problem,
                "customer_persona": f"Decision-maker in {target_customer or 'target group'} located in {location}, currently relying on fragmented or manual alternatives.",
            },
            "market_analysis": {
                "market_opportunity": f"Opportunities depend on converting willingness-to-pay within {target_customer or industry}. {sector_fact}",
                "industry_trends": f"Digital adoption, UPI/smartphone penetration, and sector specialization in {location}. {city_fact}",
                "market_demand_evidence": sector_fact + " Note: Historical VC funding indicates investor interest, not guaranteed customer demand.",
                "tam": "Estimate: Broad national addressable demand in this sector (requires verified industry report for exact ₹ value).",
                "sam": f"Estimate: Reachable segment in {location} and digitally accessible Tier-1/2 regions.",
                "som": "Estimate: Realistic Year-1 target (e.g., first 50-500 paying customers) to be modelled bottom-up in Financial Planner.",
            },
            "competitor_analysis": comp_list,
            "business_feasibility": {
                "technical_feasibility": f"Build a lean MVP first using proven tools before investing in custom infrastructure for {product_service}.",
                "market_feasibility": f"Requires 15-20 structured customer discovery interviews in {location} before committing capital.",
                "financial_feasibility": (
                    f"Starting budget of ₹{investment_num:,.0f} requires strict cost discipline; test break-even volume in Financial Planner."
                    if investment_num > 0
                    else "Budget not yet specified; calculate initial capital and monthly burn before launch."
                ),
                "operational_feasibility": f"Manageable at '{stage}' stage by focusing on one core workflow and one acquisition channel.",
            },
            "swot": {
                "strengths": [
                    f"Focused problem statement targeting {target_customer or 'a defined user group'}",
                    f"Agile early stage ({stage}) allowing fast customer feedback loops",
                ],
                "weaknesses": [
                    "Unproven willingness to pay until initial pilot sales are recorded",
                    "Limited historical brand awareness compared to funded incumbents",
                ],
                "opportunities": [
                    f"Growing digital and startup ecosystem support in {location}",
                    "Eligibility to explore Startup India / MSME / SISFS schemes if DPIIT-aligned",
                ],
                "threats": [
                    "Existing incumbents or low-cost manual alternatives",
                    "Customer acquisition cost exceeding early unit margins",
                ],
            },
            "risk_analysis": {
                "market_risks": "Customers may acknowledge the problem but delay paying for a new solution.",
                "financial_risks": "Underestimating working capital, marketing spend, or time to break-even.",
                "technical_risks": "Over-building features before validating the core user journey.",
                "operational_risks": "Onboarding bottlenecks, vendor reliability, or solo-founder bandwidth.",
                "legal_risks": "Missing GST/Udyam/sector-specific registrations (e.g., FSSAI if food-related); review Legal Guidance module.",
            },
            "recommendation": {
                "overall_assessment": (
                    f"Indicative Score: {overall_score}/100. This score is an internal guidance metric based on input completeness and historical sector context — not a statistically validated probability of success."
                ),
                "areas_to_improve": [
                    "Quantify customer pain with 15+ real interviews and a clear pricing hypothesis.",
                    "Build a bottom-up 12-month financial forecast and calculate break-even units.",
                    "Verify direct local competitors beyond funded historical startups.",
                ],
                "next_actions": [
                    "Run Market Research & Competitor Analysis for your exact city and segment.",
                    "Generate a Lean Canvas and test your Riskiest Assumption this week.",
                    "Model unit economics in the Financial Planner before spending capital.",
                ],
            },
            "follow_up_questions": missing_prompts,
        }

    return {
        "overall_score": overall_score,
        "category_scores": category_scores,
        "sections": ai_sections,
        "provider_mode": provider_mode,
        "disclaimer": "Important: This Idea Validation Score is an indicative internal guidance metric, not a guarantee or statistically validated probability of business success.",
        "generated_on": date.today().isoformat(),
    }


def run_market_research(payload: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Generate structured market research grounded in historical_startup_funding plus clear assumptions."""
    country = payload.get("country", "India").strip() or "India"
    state = payload.get("state", "").strip()
    city = payload.get("city", "").strip()
    industry = payload.get("industry", "").strip()
    segment = payload.get("customer_segment", "").strip()

    benchmark = get_sector_benchmark(industry, city, db_path=db_path)
    today_str = date.today().isoformat()

    sources: list[dict[str, str]] = [
        {
            "title": "Indian Startup Funding Rounds 2015-2026 (fliarbi/indian-startup-funding)",
            "url": "https://huggingface.co/datasets/fliarbi/indian-startup-funding",
            "published_date": "2026 (Historical dataset 2015-2026)",
            "accessed_date": today_str,
        }
    ]
    for c in benchmark["sample_companies"][:5]:
        if c.get("news_url"):
            sources.append(
                {
                    "title": f"{c['company_name']} — {c.get('news_source') or 'News Reference'}",
                    "url": c["news_url"],
                    "published_date": c.get("announced_date") or "Unknown",
                    "accessed_date": today_str,
                }
            )

    total_rounds = sum(s["rounds"] for s in benchmark["matching_sectors"])
    total_companies = sum(s["companies"] for s in benchmark["matching_sectors"])
    total_usd = sum(s["total_usd"] for s in benchmark["matching_sectors"])

    research = {
        "industry_overview": (
            f"Based on the imported Indian Startup Funding dataset, '{industry}' matching sectors show {total_rounds} recorded funding rounds across {total_companies} startups with {format_usd(total_usd)} in disclosed historical funding."
            if total_rounds > 0
            else f"No exact historical funding rounds matched '{industry}' in the imported dataset. Market overview below is marked as an educational estimate requiring primary local research."
        ),
        "market_trends": [
            f"Historical dataset records activity spanning {benchmark['yearly_trend'][0]['year']}-{benchmark['yearly_trend'][-1]['year']} across matching sectors."
            if benchmark["yearly_trend"]
            else "No historical yearly funding trend available in dataset for this exact filter.",
            f"Regional focus ({city or state or country}): validate digital payment adoption, local pricing sensitivity, and vernacular support.",
        ],
        "target_customers": segment or f"Primary buyers in {city or state or country} within {industry}",
        "customer_behaviour": "Assumption / Estimate: Indian early adopters typically compare price-to-value carefully, rely on mobile-first onboarding, and trust peer recommendations or pilot proofs.",
        "market_opportunities": [
            "Digitizing fragmented workflows for SMEs, students, or regional consumers.",
            f"Building localized solutions tailored to {city or state or country} pricing and language preferences.",
        ],
        "market_challenges": [
            "High price sensitivity and long B2B sales cycles if ROI is unclear.",
            "Customer acquisition costs rising in crowded urban metros.",
        ],
        "tam_sam_som": {
            "tam_note": "Assumption / Estimate (Requires verified industry report): Total national annual spend across India for this problem category.",
            "sam_note": f"Assumption / Estimate: Serviceable portion reachable in {city or state or country} via your chosen delivery model.",
            "som_note": "Assumption / Estimate: Realistic Year-1 obtainable customer base (compute bottom-up: target reachable buyers x conservative conversion rate x annual ticket size).",
            "data_status": "Estimate — no invented market size figures are generated without verified third-party reports.",
        },
        "regional_opportunities": (
            f"Dataset shows {benchmark['matching_cities'][0]['rounds']} recorded funding rounds in {benchmark['matching_cities'][0]['city']} across all sectors."
            if benchmark["matching_cities"]
            else f"Explore local incubators, college E-cells, and SME clusters in {city or state or country}."
        ),
        "dataset_sectors": benchmark["matching_sectors"],
        "yearly_trend": benchmark["yearly_trend"],
        "sample_companies": benchmark["sample_companies"][:8],
    }

    return {"research": research, "sources": sources}


def generate_business_plan(startup: dict[str, Any], db_path: Path | None = None) -> dict[str, str]:
    """Generate an editable 17-section business plan seeded from the selected startup and dataset."""
    name = startup.get("name", "Your Startup")
    industry = startup.get("industry", "Technology")
    desc = startup.get("business_description", "")
    category = startup.get("business_category", "General")
    prod = startup.get("product_or_service", "Product & Service")
    location = startup.get("location", "India")
    customers = startup.get("target_customers", "Target Customers")
    inv = float(startup.get("estimated_investment") or 0)
    stage = startup.get("current_stage", "Planning stage")

    benchmark = get_sector_benchmark(industry, location, db_path=db_path)
    sec_summary = (
        f"Historical dataset shows {benchmark['matching_sectors'][0]['rounds']} recorded rounds in '{benchmark['matching_sectors'][0]['sector']}' ({format_usd(benchmark['matching_sectors'][0]['total_usd'])} disclosed)."
        if benchmark["matching_sectors"]
        else f"Limited historical dataset matches for '{industry}'; verify demand via customer interviews."
    )

    return {
        "1_executive_summary": f"{name} is a {stage.lower()} {category} venture based in {location}, building a {prod.lower()} for {customers}. {desc}",
        "2_company_description": f"Legal Structure (Planned): To be chosen via Legal Guidance (Sole Proprietorship, LLP, or Pvt Ltd depending on funding goals). Headquarters: {location}. Core Focus: {industry}.",
        "3_problem_statement": f"Customers in {customers} currently face high friction, fragmented tools, or elevated costs when addressing needs related to {industry}.",
        "4_proposed_solution": f"{name} solves this through a focused {prod.lower()}: {desc}",
        "5_product_and_services": f"Core Offering ({prod}): MVP focused on the single highest-value workflow for {customers}, followed by tiered value-added features.",
        "6_target_market": f"Primary Segment: {customers} starting in {location}. Validate willingness to pay with 15-20 structured interviews before scaling.",
        "7_market_research": f"{sec_summary} Note: Market sizing (TAM/SAM/SOM) should be computed bottom-up and updated with verified industry publications.",
        "8_competitor_analysis": "Benchmark both funded sector peers (imported via Competitor Analysis from the historical dataset) and manual/offline workarounds.",
        "9_unique_value_proposition": f"Faster, simpler, and locally tailored {prod.lower()} built specifically for {customers} in {location}.",
        "10_business_model": "Primary Revenue Model: Freemium or tiered subscription / service fee. Align pricing with measurable customer ROI.",
        "11_marketing_strategy": f"Launch with hyper-local community outreach in {location}, founder-led content, college/SME partnerships, and referral loops.",
        "12_sales_strategy": "Direct founder-led pilot onboarding for the first 20 customers, converting feedback into repeatable sales playbooks.",
        "13_operational_plan": "Lean 90-day operating cadence: weekly customer discovery, fortnightly product releases, and monthly unit-economics review.",
        "14_financial_plan": (
            f"Estimated Initial Capital: ₹{inv:,.0f}. Use the Financial Planner module to track fixed vs variable costs, break-even quantity, and 1-3 year cash flow."
            if inv > 0
            else "Initial capital not yet set; complete the Financial Planner assumptions to derive break-even point and cash runway."
        ),
        "15_risk_analysis": "Key risks include slow customer adoption, pricing mismatch, and cash burn. Mitigate via pre-sales/pilots before heavy fixed commitments.",
        "16_growth_strategy": f"Prove retention in {location} first, then expand into adjacent Tier-1/Tier-2 Indian cities with strong ecosystem demand.",
        "17_future_roadmap": "Months 1-3: Validation & MVP; Months 4-6: Paid Pilot & Legal/Udyam Setup; Months 7-12: Repeatability, Scheme/Seed Funding Readiness.",
    }


def regenerate_business_plan_section(startup: dict[str, Any], section_key: str) -> str:
    """Regenerate a single business plan section cleanly."""
    fresh = generate_business_plan(startup)
    return fresh.get(section_key, "Updated section draft tailored to your startup project.")


def generate_lean_canvas(startup: dict[str, Any]) -> dict[str, str]:
    """Generate a 9-box Lean Canvas tailored to the selected startup."""
    name = startup.get("name", "Your Startup")
    industry = startup.get("industry", "Industry")
    desc = startup.get("business_description", "")
    customers = startup.get("target_customers", "Target Customers")
    location = startup.get("location", "India")
    inv = float(startup.get("estimated_investment") or 0)

    return {
        "problem": f"1. High cost or inefficiency in current {industry} workflows.\n2. Fragmented tools for {customers}.\n3. Existing alternatives: manual spreadsheets, WhatsApp, or legacy vendors.",
        "customer_segments": f"Primary: {customers} in {location}.\nEarly Adopters: Price- and time-sensitive users actively seeking a simpler alternative.",
        "unique_value_proposition": f"{name}: Clear, affordable {industry} solution helping {customers} achieve faster outcomes without complexity.",
        "solution": f"1. Core MVP workflow addressing top pain point.\n2. Simple onboarding in {location}.\n3. Built-in tracking/reporting: {desc[:160]}",
        "channels": f"1. Direct founder outreach in {location}.\n2. College E-cells / industry communities.\n3. Organic search, WhatsApp referrals, and partner ecosystems.",
        "revenue_streams": "1. Starter Free / Trial tier.\n2. Monthly subscription or per-project fee.\n3. Value-added enterprise/institutional plans (validate price with pilots).",
        "cost_structure": (
            f"1. Initial setup budget: ~₹{inv:,.0f} (estimate).\n2. Fixed costs: Cloud/tools, core team, workspace.\n3. Variable costs: Customer support, payment gateway, acquisition spend."
            if inv > 0
            else "1. Fixed costs: Infrastructure, lean team, compliance.\n2. Variable costs: Onboarding, delivery, marketing."
        ),
        "key_metrics": "1. Customer interviews completed.\n2. Activation rate (first value moment).\n3. Monthly retention & paying conversion rate.\n4. Contribution margin & break-even progress.",
        "unfair_advantage": f"Deep local insight into {customers} in {location}, rapid iteration speed, and domain-focused execution.",
    }


def generate_roadmap_tasks(startup: dict[str, Any]) -> list[dict[str, str]]:
    """Generate tailored 10-stage roadmap tasks for a startup project."""
    name = startup.get("name", "Startup")
    location = startup.get("location", "India")
    industry = startup.get("industry", "sector")
    return [
        {"stage": "Idea Development", "title": f"Define core problem & hypothesis for {name}", "description": "Write a 1-sentence problem statement and target user persona.", "priority": "High"},
        {"stage": "Market Research", "title": f"Analyze {industry} funding & city trends", "description": f"Review historical dataset trends for {industry} and {location}.", "priority": "High"},
        {"stage": "Idea Validation", "title": "Conduct 15 customer discovery interviews", "description": "Validate pain severity and current workarounds without pitching.", "priority": "High"},
        {"stage": "Business Planning", "title": "Complete Lean Canvas & 17-section Business Plan", "description": "Document value proposition, channels, and differentiation.", "priority": "Medium"},
        {"stage": "Financial Planning", "title": "Calculate Break-Even & 12-Month Cash Flow", "description": "Verify unit economics in the Financial Planner module.", "priority": "High"},
        {"stage": "Legal Preparation", "title": "Select entity type & check Udyam/GST rules", "description": "Compare Proprietorship, LLP, and Pvt Ltd in Legal Guidance.", "priority": "Medium"},
        {"stage": "MVP Development", "title": "Build and ship minimal testable prototype", "description": "Focus strictly on the single core problem workflow.", "priority": "High"},
        {"stage": "Marketing", "title": f"Launch pilot outreach in {location}", "description": "Acquire first 10-25 test users via targeted communities.", "priority": "Medium"},
        {"stage": "Business Launch", "title": "Onboard first paying customers & collect feedback", "description": "Measure retention, unit margin, and support bottlenecks.", "priority": "High"},
        {"stage": "Growth", "title": "Evaluate Startup India / SISFS / Angel readiness", "description": "Prepare verified traction deck before approaching funding programs.", "priority": "Low"},
    ]


def generate_location_comparison(payload: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Compare Indian startup cities using actual dataset activity plus transparent qualitative criteria."""
    preferred_city = payload.get("preferred_city", "").strip()
    business_type = payload.get("business_type", "Tech / SaaS").strip()
    budget = payload.get("budget", "Moderate").strip()

    city_activity = get_location_activity("", db_path=db_path)
    selected_matches = get_location_activity(preferred_city, db_path=db_path) if preferred_city else []

    # Qualitative tier profiles for major Indian hubs (explicitly non-live, educational guidance only)
    tier_notes: dict[str, dict[str, str]] = {
        "Bengaluru": {
            "infrastructure": "Strong tech parks, incubators, and cloud/startup communities",
            "transportation": "Metro & airport connectivity; peak-hour road congestion",
            "rent_guidance": "Higher commercial rent tier (verify current local quotes; not live pricing)",
            "workforce": "Deepest software, product, and startup engineering talent pool",
        },
        "Mumbai": {
            "infrastructure": "Strong financial, enterprise, and media/consumer ecosystem",
            "transportation": "Extensive suburban rail & expanding metro network",
            "rent_guidance": "Premium commercial rent tier in core business districts (non-live guidance)",
            "workforce": "Strong finance, D2C, marketing, and enterprise sales talent",
        },
        "Delhi": {
            "infrastructure": "Large NCR consumer & enterprise corridor (Delhi, Gurugram, Noida)",
            "transportation": "Extensive metro & highway network across NCR",
            "rent_guidance": "Wide range across NCR micro-markets (verify locally)",
            "workforce": "Broad operations, logistics, commerce, and tech talent",
        },
        "New Delhi": {
            "infrastructure": "Policy proximity, institutional hubs, and NCR connectivity",
            "transportation": "Metro & national rail/air hub",
            "rent_guidance": "Moderate to high depending on commercial zone (verify locally)",
            "workforce": "Policy, B2C, operations, and university graduate pool",
        },
        "Gurugram": {
            "infrastructure": "Corporate headquarters, SaaS, and logistics hub",
            "transportation": "Expressway & metro access to Delhi/IGI airport",
            "rent_guidance": "Mid-to-high office park tier (verify locally)",
            "workforce": "Strong corporate, SaaS, and operations talent",
        },
        "Hyderabad": {
            "infrastructure": "Growing tech corridors (HITEC City), T-Hub ecosystem",
            "transportation": "Metro & ring road connectivity",
            "rent_guidance": "Moderate commercial rent tier relative to Mumbai/Bengaluru",
            "workforce": "Strong engineering, pharma/healthtech, and SaaS talent",
        },
        "Pune": {
            "infrastructure": "Strong manufacturing, SaaS, and large university talent base",
            "transportation": "Improving metro & Mumbai expressway proximity",
            "rent_guidance": "Moderate commercial & co-working cost tier",
            "workforce": "Abundant engineering graduates and automotive/industrial talent",
        },
        "Chennai": {
            "infrastructure": "SaaS hub, automotive/industrial belt, and port access",
            "transportation": "Metro, rail, and port connectivity",
            "rent_guidance": "Moderate commercial cost tier",
            "workforce": "Strong B2B SaaS, hardware, and manufacturing talent",
        },
    }

    rows: list[dict[str, Any]] = []
    seen_cities: set[str] = set()
    for item in [*selected_matches, *city_activity[:8]]:
        c_name = item["city"]
        if c_name in seen_cities:
            continue
        seen_cities.add(c_name)
        meta = tier_notes.get(
            c_name,
            {
                "infrastructure": "Developing regional commercial & university ecosystem (verify local incubators)",
                "transportation": "Check regional rail, highway, and last-mile logistics",
                "rent_guidance": "Typically lower-to-moderate relative to Tier-1 metros (verify local quotes)",
                "workforce": "Emerging regional graduate pool; remote hiring may supplement niche roles",
            },
        )
        rows.append(
            {
                "city": c_name,
                "dataset_rounds": item["rounds"],
                "dataset_companies": item["unique_companies"],
                "disclosed_funding": format_usd(item["total_usd"]),
                "top_sectors": ", ".join(item.get("top_sectors") or []) or "Various",
                "infrastructure": meta["infrastructure"],
                "transportation": meta["transportation"],
                "customer_availability": f"Active startup/buyer base ({item['unique_companies']} funded startups recorded historically)",
                "supplier_access": f"Aligned with {business_type} ecosystem density",
                "rent_estimates": meta["rent_guidance"],
                "competition": "Higher in top-funded hubs; lower in Tier-2/3 cities",
                "workforce": meta["workforce"],
            }
        )

    return {
        "rows": rows[:8],
        "preferred_city": preferred_city or "Top Hubs",
        "budget_note": f"Budget tier noted: {budget}. Always verify live commercial rental quotes locally — Startup Sarthi does not invent property listings.",
    }


def run_ai_assistant(
    question: str,
    user_profile: dict[str, Any] | None = None,
    startup: dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Context-aware AI Startup & Dataset Research Assistant."""
    ds_result = answer_dataset_question(question, startup_context=startup, db_path=db_path)

    # Try OpenAI if configured, grounded strictly with our SQL facts
    if OPENAI_API_KEY:
        sys_prompt = (
            "You are Startup Sarthi AI Assistant, helping beginner Indian founders. "
            "Use the provided SQL dataset facts strictly for numbers/companies/investors — never invent statistics or companies. "
            "Clearly distinguish Dataset Facts from General Guidance and Assumptions. "
            "Return JSON: {\"reply\": \"markdown string\", \"recommended_modules\": [{\"label\": \"...\", \"url\": \"...\"}]}"
        )
        usr_prompt = json.dumps(
            {
                "question": question,
                "user_profile": user_profile or {},
                "selected_startup": startup or {},
                "dataset_facts": ds_result["facts"],
                "matched_records": ds_result["matched_records"][:6],
                "recent_history": (history or [])[-4:],
            }
        )
        parsed = _call_openai_json(sys_prompt, usr_prompt)
        if parsed and parsed.get("reply"):
            return {
                "reply": parsed["reply"],
                "matched_records": ds_result["matched_records"],
                "recommended_modules": parsed.get("recommended_modules", []),
                "provider_mode": f"openai:{OPENAI_MODEL}",
            }

    # Built-in Dataset-Grounded Assistant response
    q_low = question.lower()
    parts: list[str] = []
    modules: list[dict[str, str]] = []

    if startup:
        parts.append(f"**Active Startup Context:** *{startup['name']}* ({startup['industry']} · {startup['location']} · Stage: {startup['current_stage']})")

    if ds_result["facts"]:
        parts.append("### Dataset Facts (Indian Startup Funding 2015–2026)")
        for fact in ds_result["facts"]:
            parts.append(f"- {fact}")
        parts.append("*Note: Dataset records are historical (2015–2026); receiving funding does not guarantee current company status or success.*")

    # Contextual guidance based on intent
    if any(w in q_low for w in ["start", "begin", "first step", "next"]):
        parts.append("### Recommended Next Steps")
        parts.append(
            "1. Validate the problem with 15 target customer interviews before building.\n"
            "2. Run the **Idea Validator** to score problem clarity, customer definition, and feasibility.\n"
            "3. Map your 9 blocks in the **Lean Canvas** and test unit economics in the **Financial Planner**."
        )
        modules.extend([
            {"label": "Idea Validator", "url": "/app/validator"},
            {"label": "Lean Canvas", "url": "/app/lean-canvas"},
            {"label": "Startup Roadmap", "url": "/app/roadmap"},
        ])
    elif any(w in q_low for w in ["investment", "money", "cost", "budget", "finance", "break"]):
        inv = float(startup.get("estimated_investment") or 0) if startup else 0
        parts.append("### Financial Guidance (Estimates vs Verified Inputs)")
        if inv > 0:
            parts.append(f"- Your project lists an estimated investment of **₹{inv:,.0f}** (user estimate).")
        else:
            parts.append("- No initial investment amount is saved on your active startup yet (missing data).")
        parts.append(
            "- Break expenses into **Fixed Costs** (rent, core salaries, tools) and **Variable Cost per Unit** (materials, delivery, payment fees).\n"
            "- Calculate **Break-Even Quantity = Fixed Costs / (Selling Price - Variable Cost per Unit)** in the Financial Planner."
        )
        modules.append({"label": "Financial Planner", "url": "/app/financials"})
    elif any(w in q_low for w in ["customer", "market", "tam", "sam", "som"]):
        parts.append("### Customer & Market Guidance")
        parts.append(
            "- Define one narrow initial customer group (who feels the pain weekly and can pay today).\n"
            "- Use bottom-up sizing for SOM instead of top-down guesses."
        )
        modules.append({"label": "Market Research", "url": "/app/market-research"})
    elif any(w in q_low for w in ["competitor", "competition", "similar"]):
        parts.append("### Competitor Research Guidance")
        parts.append("- Compare both historical funded startups in your sector and manual alternatives customers use today.")
        modules.append({"label": "Competitor Analysis", "url": "/app/competitors"})
    elif any(w in q_low for w in ["legal", "register", "gst", "udyam", "llp", "pvt"]):
        parts.append("### Legal & Registration Note (Educational Guidance Only)")
        parts.append("- Choose Proprietorship/LLP for lean bootstrapping, or Pvt Ltd if raising equity VC. Review Udyam & GST thresholds in Legal Guidance.")
        modules.append({"label": "Legal Guidance", "url": "/app/legal"})
    elif any(w in q_low for w in ["fund", "scheme", "grant", "mudra", "investor"]):
        parts.append("### Funding Exploration")
        parts.append("- Explore official schemes like **Startup India Seed Fund (SISFS)**, **PMMY MUDRA**, and **Udyam** alongside historical ecosystem rounds.")
        modules.extend([
            {"label": "Funding & Schemes", "url": "/app/funding"},
            {"label": "Startup Directory", "url": "/app/directory"},
        ])
    elif not ds_result["facts"]:
        parts.append("### Guidance")
        parts.append(
            "I couldn't find exact matching records in the historical funding dataset for that specific phrasing. "
            "Try asking about specific **sectors** (e.g., *FinTech, EdTech, Retail, Automotive*), **stages** (*Seed, Series A*), **cities** (*Bengaluru, Mumbai, Delhi*), or ask for step-by-step guidance on your active startup."
        )
        modules.extend([
            {"label": "Funding Analytics", "url": "/app/research"},
            {"label": "Startup Directory", "url": "/app/directory"},
        ])

    return {
        "reply": "\n\n".join(parts),
        "matched_records": ds_result["matched_records"],
        "recommended_modules": modules[:4],
        "provider_mode": "dataset-grounded",
    }
