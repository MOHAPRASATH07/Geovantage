"""
app/core/narrative.py

Converts raw whitespace analysis + clustering results into plain-English
explanations. No black-box math to explain — every number here traces
directly back to a real, countable fact.
"""

from app.core.whitespace_analysis import analyze_market_gap, find_business_clusters
from app.core.scoring import calculate_location_score

_SUBCATEGORY_MAP = {"tea_shop": "cafe", "pharmacy": "pharmacy", "bakery": "bakery"}


def generate_full_report(lat: float, lon: float, business_type: str, graph=None) -> dict:
    """
    Combines competitor + walkability scoring, whitespace gap analysis,
    and cluster context into one plain-English report.
    Pass a pre-downloaded osmnx graph to skip the network download.
    """
    business_label = business_type.replace("_", " ")

    score_result = calculate_location_score(lat, lon, business_type=business_type, walk_minutes=10, graph=graph)
    gap_result = analyze_market_gap(lat, lon, business_type=business_type, radius_m=800)
    cluster_result = find_business_clusters(
        _SUBCATEGORY_MAP.get(business_type, "cafe"), lat, lon, radius_m=3000
    )

    lines = [
        f"Analysis for opening a {business_label} at ({lat:.4f}, {lon:.4f}):",
        "",
        f"COMPETITION: {score_result['competitor_count']} existing {business_label} business(es) within 500m.",
    ]

    if score_result["nearest_competitor_m"]:
        lines.append(f"  Nearest competitor is {score_result['nearest_competitor_m']}m away.")

    lines.append(
        f"WALKABILITY: {score_result['walkable_anchor_count']} relevant anchor(s) genuinely reachable "
        f"within a {score_result['walk_minutes']}-minute real walk, "
        f"covering {score_result['walkshed_area_km2']} km\u00b2 of walkable area."
    )

    lines += [
        f"MARKET GAP: {gap_result['verdict']}",
        f"  {gap_result['explanation']}",
    ]

    if cluster_result["cluster_count"] > 0:
        largest = cluster_result["clusters"][0]
        lines.append(
            f"MARKET PATTERN: {cluster_result['cluster_count']} natural cluster(s) of {business_label} "
            f"businesses in the wider 3km area; largest has {largest['size']} businesses — "
            f"indicating where established commercial zones are relative to this candidate site."
        )
    else:
        lines.append(
            f"MARKET PATTERN: No significant clustering of {business_label} businesses found "
            f"in the wider area — this business type is either rare here or evenly spread out."
        )

    lines += [
        "",
        "NOTE: This report is based entirely on real OpenStreetMap data — actual business locations, "
        "real street networks, and verifiable counts. It does not predict revenue or guarantee success; "
        "it surfaces real, checkable facts about competition and market gaps to support your own decision.",
    ]

    return {
        "business_type": business_type,
        "latitude": lat,
        "longitude": lon,
        "narrative": "\n".join(lines),
        "raw_data": {
            "scoring": score_result,
            "gap_analysis": gap_result,
            "clustering": cluster_result,
        },
    }
