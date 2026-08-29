"""
app/core/whitespace_analysis.py

Real-data-only market analysis. No proxy labels, no hand-tuned weights.
Two techniques, both fully defensible:

1. DBSCAN clustering — groups real POIs by physical proximity to reveal
   natural business clusters (busy strips) vs genuinely empty zones.

2. Whitespace / gap analysis — counts real anchor businesses (e.g.
   hospitals) vs real target businesses (e.g. pharmacies) in an area.
   "3 hospitals, 0 pharmacies within 800m" is a verifiable fact, not
   a prediction.
"""

import math
import numpy as np
from sklearn.cluster import DBSCAN
from sqlalchemy import text
from app.database.session import engine
from app.ingestion.ingestion_config import BUSINESS_TYPES


def _project_to_meters(lat: float, lon: float, ref_lat: float) -> tuple:
    """Rough local equirectangular projection — good enough for city-scale clustering."""
    x = lon * 111_320 * math.cos(math.radians(ref_lat))
    y = lat * 111_320
    return x, y


def find_business_clusters(subcategory: str, center_lat: float, center_lon: float,
                            radius_m: int = 3000, eps_m: int = 250, min_samples: int = 2) -> dict:
    """
    Groups real POIs of a given subcategory into spatial clusters using DBSCAN.
    Returns cluster assignments and noise points (isolated, not part of any cluster).
    """
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT name, latitude, longitude
            FROM retail_pois
            WHERE subcategory = :subcategory
              AND ST_DWithin(
                    geom::geography,
                    ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                    :radius
                  )
        """), {"subcategory": subcategory, "lat": center_lat, "lon": center_lon, "radius": radius_m}).fetchall()

    if len(rows) < min_samples:
        return {"cluster_count": 0, "clusters": [], "noise_points": len(rows), "total_points": len(rows)}

    points_m = np.array([_project_to_meters(r.latitude, r.longitude, center_lat) for r in rows])
    labels = DBSCAN(eps=eps_m, min_samples=min_samples).fit(points_m).labels_

    clusters = {}
    noise_count = 0
    for i, label in enumerate(labels):
        if label == -1:
            noise_count += 1
        else:
            clusters.setdefault(label, []).append({
                "name": rows[i].name,
                "latitude": rows[i].latitude,
                "longitude": rows[i].longitude,
            })

    cluster_summary = sorted(
        [{"cluster_id": int(cid), "size": len(m), "members": m} for cid, m in clusters.items()],
        key=lambda c: c["size"], reverse=True
    )

    return {
        "cluster_count": len(cluster_summary),
        "clusters": cluster_summary,
        "noise_points": noise_count,
        "total_points": len(rows),
    }


def analyze_market_gap(lat: float, lon: float, business_type: str, radius_m: int = 800) -> dict:
    """
    Pure counting logic — no invented weights. Compares anchor facility count
    against existing target business count. Every number is a real, verifiable count.
    """
    if business_type not in BUSINESS_TYPES:
        raise ValueError(f"Unknown business_type '{business_type}'")

    rules = BUSINESS_TYPES[business_type]
    target_subcategory = rules["subcategory"]
    anchor_subcategories = rules["preferred_nearby"]

    with engine.connect() as conn:
        target_count = conn.execute(text("""
            SELECT COUNT(*) FROM retail_pois
            WHERE subcategory = :subcat
              AND ST_DWithin(geom::geography,
                    ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius)
        """), {"subcat": target_subcategory, "lat": lat, "lon": lon, "radius": radius_m}).scalar()

        anchor_counts = {
            sub: conn.execute(text("""
                SELECT COUNT(*) FROM retail_pois
                WHERE subcategory = :subcat
                  AND ST_DWithin(geom::geography,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius)
            """), {"subcat": sub, "lat": lat, "lon": lon, "radius": radius_m}).scalar()
            for sub in anchor_subcategories
        }

    total_anchors = sum(anchor_counts.values())

    if total_anchors > 0 and target_count == 0:
        verdict = "UNSERVED"
        explanation = (
            f"{total_anchors} relevant anchor(s) present ({anchor_counts}) "
            f"but zero {business_type.replace('_', ' ')} businesses within {radius_m}m — "
            f"a verifiable gap in the market."
        )
    elif total_anchors > 0:
        ratio = round(total_anchors / target_count, 2)
        verdict = "UNDERSERVED" if ratio >= 2 else "ADEQUATELY_SERVED"
        explanation = (
            f"{total_anchors} anchor(s) present against {target_count} existing "
            f"{business_type.replace('_', ' ')} business(es) — anchor-to-business ratio: {ratio}."
        )
    else:
        verdict = "NO_ANCHOR_DEMAND"
        explanation = f"No relevant anchors ({', '.join(anchor_subcategories)}) found within {radius_m}m."

    return {
        "business_type": business_type,
        "latitude": lat,
        "longitude": lon,
        "target_business_count": target_count,
        "anchor_counts": anchor_counts,
        "total_anchors": total_anchors,
        "verdict": verdict,
        "explanation": explanation,
    }
