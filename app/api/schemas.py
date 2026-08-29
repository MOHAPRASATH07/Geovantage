"""
app/api/schemas.py

Pydantic request/response models for the FastAPI backend.
"""

from pydantic import BaseModel, Field
from typing import Optional


class AnalyzeRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90, example=11.0168)
    longitude: float = Field(..., ge=-180, le=180, example=76.9558)
    business_type: str = Field(..., example="tea_shop")
    walk_minutes: int = Field(default=10, ge=1, le=30)


class AnalyzeResponse(BaseModel):
    business_type: str
    latitude: float
    longitude: float
    narrative: str
    competitor_count: int
    nearest_competitor_m: Optional[float]
    walkable_anchor_count: int
    walkshed_area_km2: Optional[float]
    market_verdict: str
    cluster_count: int


class HealthResponse(BaseModel):
    status: str
    message: str
