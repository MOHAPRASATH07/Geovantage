"""
app/api/main.py

FastAPI backend wrapping the real-data analysis pipeline
(Weeks 3-8) into callable endpoints.
"""

import sys
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.api.schemas import AnalyzeRequest, AnalyzeResponse, HealthResponse
from app.core.narrative import generate_full_report
from app.core.walkshed import download_walk_network
from app.ingestion.ingestion_config import BUSINESS_TYPES

app = FastAPI(
    title="GeoVantage API",
    description=(
        "Real-data location intelligence: competitor density, "
        "true walkability, and market-gap analysis. "
        "No synthetic labels — every number traces to real OSM data."
    ),
    version="1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten before any public deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

DEMO_LAT, DEMO_LON = 11.0168, 76.9558
_demo_graph = None


@app.on_event("startup")
def prewarm_demo_location():
    global _demo_graph
    print("Pre-warming street network cache for demo location...")
    try:
        _demo_graph = download_walk_network(DEMO_LAT, DEMO_LON, buffer_m=3500)
        print("Demo location cache ready.")
    except Exception as e:
        print(f"Pre-warm failed (non-fatal, API still starts): {e}")


@app.get("/health", response_model=HealthResponse)
def health_check():
    return HealthResponse(status="ok", message="GeoVantage API is running")


@app.get("/business-types")
def list_business_types():
    """Returns which business types the system currently supports."""
    return {"supported_types": list(BUSINESS_TYPES.keys())}


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze_location(request: AnalyzeRequest):
    if request.business_type not in BUSINESS_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown business_type '{request.business_type}'. "
                   f"Supported: {list(BUSINESS_TYPES.keys())}",
        )

    # Reuse the pre-warmed graph if the request is near the demo location
    # (within ~3km), otherwise download fresh — honest about the latency.
    import math
    dist = math.hypot(request.latitude - DEMO_LAT, request.longitude - DEMO_LON)
    graph = _demo_graph if (dist < 0.03 and _demo_graph is not None) else None

    try:
        report = generate_full_report(request.latitude, request.longitude,
                                      request.business_type, graph=graph)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

    raw = report["raw_data"]
    return AnalyzeResponse(
        business_type=report["business_type"],
        latitude=report["latitude"],
        longitude=report["longitude"],
        narrative=report["narrative"],
        competitor_count=raw["scoring"]["competitor_count"],
        nearest_competitor_m=raw["scoring"]["nearest_competitor_m"],
        walkable_anchor_count=raw["scoring"]["walkable_anchor_count"],
        walkshed_area_km2=raw["scoring"]["walkshed_area_km2"],
        market_verdict=raw["gap_analysis"]["verdict"],
        cluster_count=raw["clustering"]["cluster_count"],
    )
