"""
app/core/scoring.py (v2 — Week 6 update)

Adds true walkability to the scoring engine. Anchor proximity now
checks whether a POI falls INSIDE the real walkshed polygon, not
just within a straight-line radius.
"""

import osmnx as ox
from shapely.geometry import Point
from app.core.spatial_queries import get_competitor_summary, find_nearby_by_category
from app.core.walkshed import generate_walksheds
from app.ingestion.ingestion_config import BUSINESS_TYPES, CATEGORY_MAPPING

# Broad categories available in the retail_pois table (used to discover anchors)
POI_CATEGORIES = {cat: True for cat in set(CATEGORY_MAPPING.values())}


def calculate_location_score(lat: float, lon: float, business_type: str,
                              walk_minutes: int = 10, graph=None) -> dict:
    """
    Scores a location using real competitor data (Week 3-4) AND
    real walkable-area anchor checks (Week 5-6).
    """
    if business_type not in BUSINESS_TYPES:
        raise ValueError(
            f"Unknown business_type '{business_type}'. "
            f"Available: {list(BUSINESS_TYPES.keys())}"
        )

    rules = BUSINESS_TYPES[business_type]
    subcategory = rules["subcategory"]
    min_dist = rules["min_competitor_distance_m"]
    max_competitors = rules["max_acceptable_competitors_in_500m"]
    preferred_nearby = rules["preferred_nearby"]

    score = 50.0
    evidence = []

    # --- Competitor analysis (straight-line is fine here — competitors
    #     matter regardless of the walk path) ---
    competitor_data = get_competitor_summary(lat, lon, subcategory, radius_m=500)
    competitor_count = competitor_data["competitor_count"]
    nearest_competitor_m = competitor_data["nearest_competitor_m"]

    if competitor_count == 0:
        score += 15
        evidence.append({"factor": "competition", "impact": 15,
                          "reason": f"No existing {subcategory} businesses within 500m."})
    elif competitor_count <= max_competitors:
        score += 5
        evidence.append({"factor": "competition", "impact": 5,
                          "reason": f"{competitor_count} competitor(s) within 500m — healthy."})
    else:
        penalty = -1 * min(20, (competitor_count - max_competitors) * 4)
        score += penalty
        evidence.append({"factor": "competition", "impact": penalty,
                          "reason": f"{competitor_count} competitors exceeds max of {max_competitors}."})

    if nearest_competitor_m is not None and nearest_competitor_m < min_dist:
        score -= 8
        evidence.append({"factor": "proximity_to_nearest_competitor", "impact": -8,
                          "reason": f"Nearest competitor only {nearest_competitor_m}m away."})

    # --- Real walkshed-based anchor check (replaces Week 4's straight-line version) ---
    print(f"Computing {walk_minutes}-min real walkshed...")
    walksheds = generate_walksheds(lat, lon, travel_times_min=[walk_minutes], network_buffer_m=1500, graph=graph)

    if not walksheds:
        evidence.append({"factor": "anchor_proximity", "impact": 0,
                          "reason": "Could not compute walkshed (insufficient street network data)."})
        walkable_anchor_count = 0
        walkshed_area_km2 = None
    else:
        walkshed_polygon = walksheds[0]["polygon"]
        walkshed_crs = walksheds[0]["crs"]
        walkshed_area_km2 = round(walksheds[0]["area_m2"] / 1_000_000, 3)

        candidate_anchors = []
        for category_name in POI_CATEGORIES.keys():
            nearby = find_nearby_by_category(lat, lon, category_name, radius_m=1500)
            relevant = [p for p in nearby if p["subcategory"] in preferred_nearby]
            candidate_anchors.extend(relevant)

        # The walkshed polygon is built in a projected metres-CRS (the local
        # UTM zone around the query point) but anchor coords come from PostGIS
        # in EPSG:4326 (lon/lat). We must reproject each anchor into the same
        # metres-CRS as the polygon, otherwise every contains() check returns
        # False silently. If the polygon or CRS is missing, fall back to
        # no walkable anchors (better than a silent false zero).
        walkable_anchors = []
        if walkshed_polygon is not None and walkshed_crs is not None:
            for a in candidate_anchors:
                projected = ox.projection.project_geometry(
                    Point(a["longitude"], a["latitude"]),
                    crs="EPSG:4326",
                    to_crs=walkshed_crs,
                )[0]
                if walkshed_polygon.contains(projected):
                    walkable_anchors.append(a)
        walkable_anchor_count = len(walkable_anchors)

        if walkable_anchor_count > 0:
            anchor_boost = min(20, walkable_anchor_count * 5)
            score += anchor_boost
            nearest = min(walkable_anchors, key=lambda x: x["distance_m"])
            evidence.append({
                "factor": "true_walkable_anchor_proximity",
                "impact": anchor_boost,
                "reason": f"{walkable_anchor_count} relevant anchor(s) genuinely reachable "
                          f"within a {walk_minutes}-min walk (closest: {nearest['subcategory']}, "
                          f"{nearest['distance_m']}m by straight line) — "
                          f"walkable area: {walkshed_area_km2} km^2."
            })
        else:
            score -= 10
            evidence.append({
                "factor": "true_walkable_anchor_proximity",
                "impact": -10,
                "reason": f"No relevant anchors ({', '.join(preferred_nearby)}) actually "
                          f"reachable within a real {walk_minutes}-min walk, even if some "
                          f"appear close in straight-line distance."
            })

    final_score = round(max(0, min(100, score)), 1)

    if final_score >= 70:
        recommendation = "RECOMMENDED"
    elif final_score >= 50:
        recommendation = "MODERATE_RISK"
    else:
        recommendation = "HIGH_RISK"

    return {
        "business_type": business_type,
        "latitude": lat,
        "longitude": lon,
        "score": final_score,
        "recommendation": recommendation,
        "competitor_count": competitor_count,
        "nearest_competitor_m": nearest_competitor_m,
        "walkable_anchor_count": walkable_anchor_count,
        "walkshed_area_km2": walkshed_area_km2,
        "walk_minutes": walk_minutes,
        "evidence": evidence,
    }
