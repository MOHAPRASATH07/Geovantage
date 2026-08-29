"""
app/ingestion/osm_ingester.py

Pulls POIs from OpenStreetMap's Overpass API and persists them using a direct
engine.connect() connection. Required for Supabase / PgBouncer compatibility
because session-based ORM commits can silently no-op behind the connection
pooler.
"""

import json
import sys
import time
import requests
from sqlalchemy import text
from app.ingestion.base_ingester import BaseIngester
from app.database.session import engine

# Force UTF-8 on Windows consoles so Tamil/Unicode names print cleanly.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
from app.ingestion.ingestion_config import (
    get_all_amenity_tags,
    get_all_shop_tags,
    get_category_for_amenity,
)

# Mirrors tried in order. The official endpoint is first; the mail.ru mirror
# was removed because it frequently 504s on medium-sized queries.
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# HTTP statuses worth retrying — 504/502/503/429 are transient infra errors.
RETRYABLE_STATUSES = {429, 502, 503, 504}
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 3


class OSMIngester(BaseIngester):
    source_name = "osm"

    def __init__(self, db=None, city_id=None):
        # db/city_id accepted for API compatibility but unused — we drive
        # writes through engine.connect() to dodge PgBouncer session issues.
        self.city_id = city_id

    def _post_overpass(self, query: str) -> requests.Response:
        """POST query, cycling through mirrors and retrying on transient errors."""
        last_error = None
        headers = {
            "User-Agent": "Geovantage/0.1 (https://github.com/MOHAPRASATH07/Geovantage)",
            "Accept": "*/*",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        payload = query.encode("utf-8")

        for url in OVERPASS_ENDPOINTS:
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    response = requests.post(url, data=payload, headers=headers, timeout=120)
                except requests.RequestException as e:
                    last_error = e
                    print(f"  [{url}] network error (attempt {attempt}/{MAX_RETRIES}): {e}")
                    time.sleep(BACKOFF_BASE_SECONDS * attempt)
                    continue

                if response.ok:
                    return response

                last_error = f"HTTP {response.status_code} from {url}"
                print(f"  [{url}] {last_error} (attempt {attempt}/{MAX_RETRIES})")

                if response.status_code in RETRYABLE_STATUSES and attempt < MAX_RETRIES:
                    time.sleep(BACKOFF_BASE_SECONDS * attempt)
                    continue

                # Non-retryable: move on to the next mirror immediately.
                break

        if isinstance(last_error, Exception):
            raise last_error
        raise RuntimeError(f"All Overpass mirrors failed. Last error: {last_error}")

    def fetch_raw_data(self, lat: float, lon: float, radius_m: int) -> list:
        amenity_tags = get_all_amenity_tags()
        shop_tags = get_all_shop_tags()

        # Convert radius to a rough lat/lon bbox for index-level filtering
        # (around: is a post-filter and is what kills Overpass on dense cities)
        lat_delta = radius_m / 111_320.0
        cos_lat = max(0.01, abs(__import__("math").cos(__import__("math").radians(lat))))
        lon_delta = radius_m / (111_320.0 * cos_lat)
        bbox = (lat - lat_delta, lon - lon_delta, lat + lat_delta, lon + lon_delta)
        bbox_str = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"

        # nwr covers nodes, ways, and relations in one clause set
        amenity_clauses = " ".join(
            f'nwr["amenity"="{tag}"]({bbox_str});' for tag in amenity_tags
        )
        shop_clauses = " ".join(
            f'nwr["shop"="{tag}"]({bbox_str});' for tag in shop_tags
        )

        query = (
            f'[out:json][timeout:60];'
            f'({amenity_clauses} {shop_clauses} '
            f'nwr["railway"="station"]({bbox_str}););'
            f'out center;'
        )

        print(f"Sending query to Overpass API (radius={radius_m}m)...")
        response = self._post_overpass(query)

        elements = response.json().get("elements", [])
        print(f"Overpass returned {len(elements)} raw elements")
        return elements

    def normalize_record(self, raw_record: dict):
        # ways/relations (from out center) carry coords under "center"
        if "lat" in raw_record and "lon" in raw_record:
            lat, lon = raw_record["lat"], raw_record["lon"]
        elif "center" in raw_record:
            lat, lon = raw_record["center"]["lat"], raw_record["center"]["lon"]
        else:
            return None

        tags = raw_record.get("tags", {})
        amenity_value = (
            tags.get("amenity")
            or tags.get("shop")
            or tags.get("railway")
        )

        if not amenity_value:
            return None

        category = get_category_for_amenity(amenity_value)

        return {
            "osm_id": raw_record.get("id"),
            "name": tags.get("name", "Unnamed"),
            "latitude": lat,
            "longitude": lon,
            "category": category,
            "subcategory": amenity_value,
            "tags": tags,
        }

    def _persist(self, records: list) -> dict:
        """Upsert records using engine.connect() so writes are visible immediately."""
        inserted = 0
        updated = 0
        skipped = 0

        with engine.connect() as conn:
            for i, rec in enumerate(records):
                try:
                    result = conn.execute(
                        text("""
                            INSERT INTO retail_pois
                                (osm_id, name, latitude, longitude, geom,
                                 category, subcategory, source, tags)
                            VALUES
                                (:osm_id, :name, :lat, :lon,
                                 ST_SetSRID(ST_MakePoint(:lon, :lat), 4326),
                                 :category, :subcategory, :source, CAST(:tags AS JSONB))
                            ON CONFLICT (osm_id) DO UPDATE SET
                                name = EXCLUDED.name,
                                category = EXCLUDED.category,
                                subcategory = EXCLUDED.subcategory,
                                latitude = EXCLUDED.latitude,
                                longitude = EXCLUDED.longitude,
                                geom = EXCLUDED.geom,
                                tags = EXCLUDED.tags,
                                updated_at = now()
                        """),
                        {
                            "osm_id": rec["osm_id"],
                            "name": rec["name"],
                            "lat": rec["latitude"],
                            "lon": rec["longitude"],
                            "category": rec.get("category", "Other"),
                            "subcategory": rec.get("subcategory"),
                            "source": self.source_name,
                            "tags": json.dumps(rec.get("tags", {}), ensure_ascii=False),
                        },
                    )
                    # rowcount == 1 for INSERT, 2 for UPDATE on PostgreSQL
                    if result.rowcount == 1:
                        inserted += 1
                        print(f"  Row {i} inserted OK (osm_id={rec.get('osm_id')})")
                    else:
                        updated += 1
                        print(f"  Row {i} updated OK (osm_id={rec.get('osm_id')})")
                except Exception as e:
                    skipped += 1
                    print(f"  Row {i} FAILED: {e}")

            print(f"About to commit. inserted={inserted} updated={updated} skipped={skipped}")
            conn.commit()
            print(f"[OK] Committed {inserted} records (updated {updated})")

        return {
            "attempted": len(records),
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
        }

    def run_import(self, lat: float, lon: float, radius_m: int, location_name: str = "Unknown") -> dict:
        """Main entry point for CLI import."""
        print(f"\n=== OSM Import for {location_name} ===")
        print(f"Center: ({lat}, {lon}), Radius: {radius_m}m\n")

        raw_data = self.fetch_raw_data(lat, lon, radius_m)

        normalized = []
        for raw in raw_data:
            rec = self.normalize_record(raw)
            if rec:
                normalized.append(rec)

        print(f"\nNormalized {len(normalized)} records")

        stats = self._persist(normalized)
        stats["status"] = "Success"
        return stats
