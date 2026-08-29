"""
scripts/import_osm_data.py

Runs the OSM ingester for a given location and prints detailed debugging output.
"""

import sys

# Force UTF-8 on Windows so non-ASCII names print cleanly (e.g. from OSM data).
# Done before any other imports so the encoding sticks for the whole process.
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path

# Make `app` importable when running this script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import traceback

try:
    print("Step 1: Importing modules...")
    from app.ingestion.osm_ingester import OSMIngester
    print("[OK] OSMIngester imported successfully")

    print("\nStep 2: Creating ingester instance...")
    ingester = OSMIngester()
    print("[OK] Ingester created")

    print("\nStep 3: Running import...")
    LAT = 11.0168
    LON = 76.9558
    RADIUS_M = 3000

    result = ingester.run_import(LAT, LON, RADIUS_M, location_name="Coimbatore")
    print("[OK] Import completed")

    print("\n=== RESULTS ===")
    print(f"Status: {result['status']}")
    print(f"Attempted: {result['attempted']}")
    print(f"Inserted: {result['inserted']}")
    print(f"Skipped: {result['skipped']}")

except Exception as e:
    print(f"\n[ERROR] {e}")
    print("\nFull traceback:")
    traceback.print_exc()
    sys.exit(1)
