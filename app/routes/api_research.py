"""API routes for the Indian Startup Funding Research & Analytics dataset."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.services.funding_analytics import (
    answer_dataset_question,
    find_dataset_competitors,
    get_company_profile,
    get_dataset_overview,
    get_filter_options,
    get_funding_guidance_data,
    get_location_activity,
    get_sector_benchmark,
    search_funding_directory,
)


async def api_research_overview(request: Request) -> Response:
    data = get_dataset_overview()
    return JSONResponse(data)


async def api_research_filters(request: Request) -> Response:
    return JSONResponse(get_filter_options())


async def api_research_directory(request: Request) -> Response:
    qp = request.query_params
    year_val = None
    if qp.get("year"):
        try:
            year_val = int(qp["year"])
        except ValueError:
            year_val = None
    min_amt = None
    if qp.get("min_amount"):
        try:
            min_amt = float(qp["min_amount"])
        except ValueError:
            min_amt = None
    max_amt = None
    if qp.get("max_amount"):
        try:
            max_amt = float(qp["max_amount"])
        except ValueError:
            max_amt = None
    try:
        page = int(qp.get("page", "1"))
    except ValueError:
        page = 1
    try:
        page_size = int(qp.get("page_size", "25"))
    except ValueError:
        page_size = 25

    res = search_funding_directory(
        q=qp.get("q", ""),
        sector=qp.get("sector", ""),
        city=qp.get("city", ""),
        year=year_val,
        stage=qp.get("stage", ""),
        min_amount=min_amt,
        max_amount=max_amt,
        disclosure=qp.get("disclosure", "all"),
        sort_by=qp.get("sort_by", "announced_date"),
        sort_dir=qp.get("sort_dir", "desc"),
        page=page,
        page_size=page_size,
    )
    return JSONResponse(res)


async def api_research_company(request: Request) -> Response:
    company_name = request.path_params.get("company_name", "")
    profile = get_company_profile(company_name)
    if not profile:
        return JSONResponse({"error": "Startup not found in dataset."}, status_code=404)
    return JSONResponse(profile)


async def api_research_sector_benchmark(request: Request) -> Response:
    sector = request.query_params.get("sector", "")
    city = request.query_params.get("city", "")
    return JSONResponse(get_sector_benchmark(sector, city))


async def api_research_competitors(request: Request) -> Response:
    qp = request.query_params
    items = find_dataset_competitors(
        sector=qp.get("sector", ""),
        city=qp.get("city", ""),
        keyword=qp.get("q", ""),
        limit=20,
    )
    return JSONResponse({"items": items})


async def api_research_funding_guidance(request: Request) -> Response:
    qp = request.query_params
    return JSONResponse(get_funding_guidance_data(stage=qp.get("stage", ""), sector=qp.get("sector", "")))


async def api_research_locations(request: Request) -> Response:
    city = request.query_params.get("city", "")
    return JSONResponse({"items": get_location_activity(city)})


async def api_research_ask(request: Request) -> Response:
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)
    question = str(data.get("question", "")).strip()
    if not question:
        return JSONResponse({"error": "Please enter a question."}, status_code=400)
    res = answer_dataset_question(question)
    return JSONResponse(res)


api_research_routes = [
    Route("/api/research/overview", api_research_overview, methods=["GET"]),
    Route("/api/research/filters", api_research_filters, methods=["GET"]),
    Route("/api/research/directory", api_research_directory, methods=["GET"]),
    Route("/api/research/company/{company_name:path}", api_research_company, methods=["GET"]),
    Route("/api/research/sector-benchmark", api_research_sector_benchmark, methods=["GET"]),
    Route("/api/research/competitors", api_research_competitors, methods=["GET"]),
    Route("/api/research/funding-guidance", api_research_funding_guidance, methods=["GET"]),
    Route("/api/research/locations", api_research_locations, methods=["GET"]),
    Route("/api/research/ask", api_research_ask, methods=["POST"]),
]
