"""
app/database/session.py

Manages the SQLAlchemy connection to Supabase (PostgreSQL + PostGIS).
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL not found in .env file. Check your setup.")

# pool_pre_ping avoids stale connection errors after Supabase idles
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def get_db():
    """Dependency for FastAPI routes later."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()