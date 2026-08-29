
"""
app/core/spatial_queries.py

Core spatial search functions. Uses engine.connect() directly —
same pattern as base_ingester.py, avoids PgBouncer session issues.
"""

from sqlalchemy import text
from app.database.session import engine


def find_nearby_competitors(lat: float, lon: float, subcategory: str, radius_m: int = 500) -> list:
    """
    Finds all POIs matching a subcategory (e.g. 'cafe') within radius_m
    meters of (lat, lon). Uses ST_DWithin so PostgreSQL filters using the
    GiST index (bounding-box check) before computing exact distances —
    this is what keeps queries fast even with large datasets.
    """
    query = text("""
        SELECT
            id,
            name,
            subcategory,
            latitude,
            longitude,
            ST_Distance(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
            ) AS distance_m
        FROM retail_pois
        WHERE subcategory = :subcategory
          AND ST_DWithin(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                :radius
              )
        ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
    """)

    with engine.connect() as conn:
        result = conn.execute(query, {
            "lat": lat, "lon": lon, "subcategory": subcategory, "radius": radius_m
        })
        rows = result.fetchall()

    return [
        {
            "id": row.id,
            "name": row.name if row.name and row.name.strip() else "Unnamed",
            "subcategory": row.subcategory,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "distance_m": round(row.distance_m, 1),
        }
        for row in rows
    ]


def find_nearby_by_category(lat: float, lon: float, category: str, radius_m: int = 500) -> list:
    """
    Same as above but filters by broader category (e.g. 'Food', 'Healthcare')
    instead of exact subcategory. Useful for counting all anchors of a type.
    """
    query = text("""
        SELECT
            id,
            name,
            category,
            subcategory,
            latitude,
            longitude,
            ST_Distance(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
            ) AS distance_m
        FROM retail_pois
        WHERE category = :category
          AND ST_DWithin(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                :radius
              )
        ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
    """)

    with engine.connect() as conn:
        result = conn.execute(query, {
            "lat": lat, "lon": lon, "category": category, "radius": radius_m
        })
        rows = result.fetchall()

    return [
        {
            "id": row.id,
            "name": row.name if row.name and row.name.strip() else "Unnamed",
            "category": row.category,
            "subcategory": row.subcategory,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "distance_m": round(row.distance_m, 1),
        }
        for row in rows
    ]


def get_competitor_summary(lat: float, lon: float, subcategory: str, radius_m: int = 500) -> dict:
    """
    Returns a summary dict: count, nearest distance, and the raw list.
    This is what the scoring engine (Week 5) will consume.
    """
    competitors = find_nearby_competitors(lat, lon, subcategory, radius_m)

    return {
        "competitor_count": len(competitors),
        "nearest_competitor_m": competitors[0]["distance_m"] if competitors else None,
        "competitors": competitors,
    }
