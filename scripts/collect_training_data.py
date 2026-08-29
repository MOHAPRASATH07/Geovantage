"""
scripts/collect_training_data.py

Samples random points around a center location, computes features
(Week 3-6 scoring engine) and labels (Week 7 waterfall, OSM-only since
no Google billing), and writes everything to a CSV for XGBoost training.

Writes incrementally row-by-row so a crash or interrupt doesn't lose
progress — just re-run and it appends further rows.
"""

import sys
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import csv
import os
import random
import time
from app.core.scoring import calculate_location_score
from app.core.walkshed import download_walk_network
from app.ml.label_enrichment import get_training_label

# Coimbatore center + a ~2.2km box around it
CENTER_LAT, CENTER_LON = 11.0168, 76.9558
LAT_SPREAD = 0.02    # ~2.2km — safely inside the 3km import radius
LON_SPREAD = 0.02

OUTPUT_CSV = "training_data.csv"

CSV_COLUMNS = [
    "latitude", "longitude", "business_type",
    "competitor_count", "nearest_competitor_m",
    "walkable_anchor_count", "walkshed_area_km2",
    "label_score", "label_source", "label_confidence",
]


def sample_random_point():
    lat = CENTER_LAT + random.uniform(-LAT_SPREAD, LAT_SPREAD)
    lon = CENTER_LON + random.uniform(-LON_SPREAD, LON_SPREAD)
    return round(lat, 6), round(lon, 6)


def collect(n_points: int = 15, business_types: list = None):
    if business_types is None:
        business_types = ["tea_shop"]

    print("Downloading street network once for all sample points...")
    graph = download_walk_network(CENTER_LAT, CENTER_LON, buffer_m=3500)

    file_exists = os.path.isfile(OUTPUT_CSV)
    write_header = not file_exists

    with open(OUTPUT_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if write_header:
            writer.writeheader()

        total = n_points * len(business_types)
        done = 0

        for business_type in business_types:
            for i in range(n_points):
                lat, lon = sample_random_point()
                done += 1
                print(f"[{done}/{total}] {business_type} at ({lat}, {lon})...")

                try:
                    score_result = calculate_location_score(
                        lat, lon, business_type=business_type, walk_minutes=10, graph=graph
                    )
                    label_result = get_training_label(lat, lon, business_type)

                    row = {
                        "latitude": lat,
                        "longitude": lon,
                        "business_type": business_type,
                        "competitor_count": score_result["competitor_count"],
                        "nearest_competitor_m": score_result["nearest_competitor_m"],
                        "walkable_anchor_count": score_result["walkable_anchor_count"],
                        "walkshed_area_km2": score_result["walkshed_area_km2"],
                        "label_score": label_result["label_score"],
                        "label_source": label_result["source"],
                        "label_confidence": label_result["confidence"],
                    }

                    writer.writerow(row)
                    f.flush()  # write to disk immediately, don't lose progress

                    print(f"  -> label={row['label_score']} "
                          f"source={row['label_source']} "
                          f"competitors={row['competitor_count']} "
                          f"anchors={row['walkable_anchor_count']}")

                except Exception as e:
                    print(f"  FAILED: {e}")
                    continue

    print(f"\nDone. Data saved to {OUTPUT_CSV}")


if __name__ == "__main__":
    collect(n_points=15, business_types=["tea_shop"])
