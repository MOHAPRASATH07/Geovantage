"""
scripts/setup_database.py

Creates all tables defined in app/database/models.py in your Supabase database.
Run this once to initialize the schema.
"""

from app.database.session import engine, Base
from app.database import models  # noqa: F401 — import registers models with Base

if __name__ == "__main__":
    print("Creating tables in Supabase...")
    Base.metadata.create_all(engine)
    print("Done. Tables created: retail_pois, location_analyses, "
          "business_vertical_rules, data_import_logs")