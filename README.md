# GeoVantage

Real-data location intelligence for small business owners. Given a map coordinate and a business type, GeoVantage tells you how competitive the area is, how walkable it is to real anchor businesses, and whether the market is genuinely underserved — using only verifiable, open data.

**No synthetic scoring. No fake labels. Every number traces back to a real, countable fact.**

---

## What it does

Click a location on the map, pick a business type (tea shop, pharmacy, bakery), and get:

- **Competitor density** — how many of the same business type exist within 500m, from real OSM data
- **True walkability** — how many relevant anchor businesses (hospitals, colleges, transit) are genuinely reachable within a real street-network walk, not a straight-line radius
- **Market gap verdict** — `UNSERVED`, `UNDERSERVED`, `ADEQUATELY_SERVED`, or `NO_ANCHOR_DEMAND`, based on a plain anchor-to-business ratio anyone can independently verify
- **Cluster context** — where this business type naturally concentrates in the wider area (DBSCAN on real coordinates), so you can see whether you're near an established commercial strip or in genuinely empty territory
- **Plain-English narrative** — a readable report combining all of the above, with an honest disclaimer about what it does and doesn't claim to know

---

## What's real vs what's not

| What's real | What's not (yet) |
|---|---|
| OSM POI data (584 POIs, 3km radius, Coimbatore) | Revenue or footfall prediction |
| Real street-network walkshed via OSMnx + Overpass | Demand forecasting |
| DBSCAN clustering on actual coordinates | Ratings or review data (no Google API key) |
| Anchor-to-business ratio as market gap signal | Trained ML model (see Roadmap) |
| FastAPI backend + Streamlit map interface | Multi-city coverage |

This is an honest v1. The analysis is genuinely useful for what it claims — surfacing real competitive and geographic facts — and genuinely limited in what it doesn't claim.

---

## Architecture

```
scripts/import_osm_data.py     # pulls POIs from Overpass → Supabase (PostGIS)
app/
  ingestion/osm_ingester.py    # Overpass query + upsert logic
  core/
    spatial_queries.py         # PostGIS competitor + anchor queries
    walkshed.py                # OSMnx street-network isochrone (real walkability)
    scoring.py                 # competitor + walkability scoring
    whitespace_analysis.py     # DBSCAN clustering + market gap counting
    narrative.py               # combines all three into a plain-English report
  api/
    main.py                    # FastAPI endpoints (/analyze, /health, /business-types)
    schemas.py                 # Pydantic request/response models
frontend/
  app.py                       # Streamlit click-to-analyze map dashboard
```

**Data flow:** Overpass API → PostGIS (Supabase) → spatial queries → walkshed → gap analysis → FastAPI → Streamlit

---

## Running locally

### Prerequisites

- Python 3.12
- A Supabase project with PostGIS enabled
- `.env` file with `DATABASE_URL`

### Setup

```bash
git clone https://github.com/<your-username>/geovantage.git
cd geovantage
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

### Import OSM data

```bash
python -m scripts.import_osm_data
```

Pulls ~584 POIs for Coimbatore (3km radius) from OpenStreetMap into your Supabase database.

### Run the API

```bash
uvicorn app.api.main:app --reload
```

Pre-warms the street network cache for the demo location on startup. First request to a new area takes ~70s (real Overpass download); cached areas respond in ~4s.

### Run the dashboard

```bash
streamlit run frontend/app.py
```

Opens at `http://localhost:8501`. Click anywhere near Coimbatore (that's where the imported data is), pick a business type, and click Analyze.

---

## Technical decisions worth noting

**Why OSMnx for walkability instead of straight-line radius?**
A 500m straight-line radius ignores rivers, highways, dead ends, and gated areas. OSMnx runs Dijkstra over the real street graph, so "10-minute walk" means an actual 10-minute walk, not a circle on a map.

**Why DBSCAN for clustering instead of a grid?**
DBSCAN finds natural density clusters without requiring you to specify how many clusters exist. It also explicitly labels isolated points as noise — which is honest signal, not a failure.

**Why anchor-to-business ratio instead of a scoring formula?**
A formula with hand-tuned weights (e.g. "competition = 30 points, walkability = 40 points") is not science — it's opinion dressed as math. A ratio of 12 anchors to 3 pharmacies is a fact. The interpretation is left to the user, which is more honest.

**Why cross-reference OSM + Overture Maps (roadmap)?**
OSM is crowdsourced. Overture merges OSM with Foursquare's donated dataset and adds corporate-curated confidence scores and contact-info completeness. Cross-referencing two independent open datasets is a real, defensible technical decision — most projects rely on a single source.

---

## Roadmap (v2 and beyond)

These are planned next steps, clearly labeled as not yet built:

| Phase | What | Why |
|---|---|---|
| 9 | Automated OSM data refresh (weekly cron) | Data goes stale; freshness matters for real decisions |
| 10 | Overture Maps integration via DuckDB | Richer POI data, confidence scores, contact-info completeness — no API key required |
| 11 | Multi-city support (configurable center + radius) | Currently hardcoded to Coimbatore |
| 12 | Supervised model on real labels | Replace ratio heuristic with XGBoost trained on Google Places ratings (requires billing) |
| 13 | SHAP explainability on the model | Once there's a real model, explain it properly |
| 14 | Hugging Face Spaces deployment | Public shareable link |
| 15 | Street-view integration | Visual confirmation of the candidate site |
| 16 | Demand forecasting | Foot traffic proxies (Meta Movement, Safegraph if accessible) |

Phase 9 is the honest "next" step — everything else depends on having fresh, reliable data first.

---

## Known limitations

- **Single city only** — data is imported for Coimbatore center (11.0168, 76.9558), 3km radius. Clicking outside this area returns zeros, which is correct (no data), not a bug.
- **OSM completeness varies** — some businesses aren't in OSM. The analysis is only as complete as the underlying data.
- **Walkshed download latency** — first request to an uncached area takes ~70s (real street network download from Overpass). OSMnx caches results locally, so repeat requests are fast.
- **No demand signal** — this tool tells you about supply (existing businesses) and access (walkability). It says nothing about whether people actually want to buy what you're selling.

---

## License

MIT
