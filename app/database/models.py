"""
app/database/models.py

SQLAlchemy ORM models matching the Phase 1 schema design.
These mirror PHASE_1_DATABASE_SCHEMA.sql exactly.
"""

from sqlalchemy import (
    Column, BigInteger, Integer, Float, String, Text,
    DateTime, JSON, ARRAY
)
from sqlalchemy.sql import func
from geoalchemy2 import Geometry
from app.database.session import Base


class RetailPOI(Base):
    __tablename__ = "retail_pois"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    osm_id = Column(BigInteger, unique=True, nullable=True)

    name = Column(Text, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    geom = Column(Geometry(geometry_type="POINT", srid=4326), nullable=False)
    address = Column(Text, nullable=True)

    category = Column(Text, nullable=False)        # "Food", "Healthcare", etc.
    subcategory = Column(Text, nullable=True)       # "cafe", "pharmacy", etc.
    amenity_type = Column(Text, nullable=True)

    source = Column(Text, default="osm")
    source_url = Column(Text, nullable=True)

    tags = Column(JSON, nullable=True)              # Raw OSM tags

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now())
    data_quality_score = Column(Float, default=0.5)


class LocationAnalysis(Base):
    __tablename__ = "location_analyses"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    geom = Column(Geometry(geometry_type="POINT", srid=4326), nullable=False)
    address = Column(Text, nullable=True)

    business_type = Column(Text, nullable=False)
    business_vertical = Column(Text, nullable=True)

    opportunity_score = Column(Float, nullable=True)
    risk_score = Column(Float, nullable=True)
    final_recommendation_score = Column(Float, nullable=True)
    confidence_level = Column(Float, nullable=True)

    competitor_count = Column(Integer, nullable=True)
    competitor_density = Column(Float, nullable=True)
    nearest_competitor_meters = Column(Float, nullable=True)

    transit_accessibility_score = Column(Float, nullable=True)
    nearest_transit_meters = Column(Float, nullable=True)

    amenity_diversity_score = Column(Float, nullable=True)
    population_proxy_score = Column(Float, nullable=True)

    recommendation = Column(Text, nullable=True)
    explanation_text = Column(Text, nullable=True)
    alternative_suggestions = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=func.now())
    model_version = Column(Text, default="1.0")


class BusinessVerticalRule(Base):
    __tablename__ = "business_vertical_rules"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    business_type = Column(Text, unique=True, nullable=False)
    vertical_category = Column(Text, nullable=True)

    competitor_weight = Column(Float, default=0.25)
    transit_weight = Column(Float, default=0.20)
    amenity_weight = Column(Float, default=0.20)
    population_weight = Column(Float, default=0.20)
    walkability_weight = Column(Float, default=0.15)

    opportunity_threshold = Column(Float, default=60)
    risk_threshold = Column(Float, default=40)

    preferred_nearby_categories = Column(ARRAY(Text), nullable=True)

    min_competitor_distance_m = Column(Float, default=100)
    max_acceptable_competitor_distance_m = Column(Float, default=2000)

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now())


class DataImportLog(Base):
    __tablename__ = "data_import_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    source = Column(Text, nullable=False)
    import_type = Column(Text, nullable=True)

    location_name = Column(Text, nullable=True)
    bounding_box = Column(Geometry(geometry_type="POLYGON", srid=4326), nullable=True)

    records_attempted = Column(BigInteger, nullable=True)
    records_inserted = Column(BigInteger, nullable=True)
    records_failed = Column(BigInteger, nullable=True)

    import_duration_seconds = Column(Float, nullable=True)

    status = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=func.now())