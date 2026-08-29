"""
app/ingestion/base_ingester.py
Uses engine.connect() directly. Required for Supabase compatibility.
"""

import math
from datetime import datetime
from sqlalchemy import text
from app.database.session import engine


class BaseIngester:
    source_name = "unknown"

    def fetch_raw_data(self, lat, lon, radius_m):
        raise NotImplementedError

    def normalize_record(self, raw_record):
        raise NotImplementedError

    def run_import(self, lat, lon, radius_m, location_name=""):
        start_time = datetime.now()
        inserted, skipped, attempted = 0, 0, 0
        status = "success"
        error_message = None

        try:
            raw_records = self.fetch_raw_data(lat, lon, radius_m)
            attempted = len(raw_records)
            print(f"Fetched {attempted} records from source")

            with engine.connect() as conn:
                for i, raw in enumerate(raw_records):
                    normalized = self.normalize_record(raw)
                    if normalized is None:
                        skipped += 1
                        continue

                    try:
                        conn.execute(text("""
                            INSERT INTO retail_pois
                                (osm_id, name, latitude, longitude, geom,
                                 category, subcategory, source, tags)
                            VALUES
                                (:osm_id, :name, :lat, :lon,
                                 ST_SetSRID(ST_MakePoint(:lon, :lat), 4326),
                                 :category, :subcategory, :source, :tags::jsonb)
                            ON CONFLICT (osm_id) DO NOTHING
                        """), {
                            "osm_id": normalized.get("osm_id"),
                            "name": normalized.get("name"),
                            "lat": normalized["latitude"],
                            "lon": normalized["longitude"],
                            "category": normalized.get("category", "Other"),
                            "subcategory": normalized.get("subcategory"),
                            "source": self.source_name,
                            "tags": str(normalized.get("tags", {})),
                        })
                        inserted += 1
                        print(f"  Row {i} inserted OK (osm_id={normalized.get('osm_id')})")

                    except Exception as e:
                        skipped += 1
                        print(f"  Row {i} FAILED: {e}")

                print(f"About to commit. inserted={inserted} skipped={skipped}")
                conn.commit()
                print(f"[OK] Committed {inserted} records")

        except Exception as e:
            status = "failed"
            error_message = str(e)
            print(f"[ERROR] {e}")

        finally:
            duration = (datetime.now() - start_time).total_seconds()
            try:
                with engine.connect() as log_conn:
                    log_conn.execute(text("""
                        INSERT INTO data_import_logs
                            (source, import_type, location_name,
                             records_attempted, records_inserted,
                             records_failed, import_duration_seconds,
                             status, error_message)
                        VALUES
                            (:source, :type, :location,
                             :attempted, :inserted, :failed,
                             :duration, :status, :error)
                    """), {
                        "source": self.source_name,
                        "type": "pois",
                        "location": location_name,
                        "attempted": attempted,
                        "inserted": inserted,
                        "failed": skipped,
                        "duration": duration,
                        "status": status,
                        "error": error_message,
                    })
                    log_conn.commit()
            except Exception as log_err:
                print(f"Log write failed: {log_err}")

        return {
            "attempted": attempted,
            "inserted": inserted,
            "skipped": skipped,
            "status": status,
        }
