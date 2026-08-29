"""
frontend/app.py

Streamlit dashboard for GeoVantage. Calls the FastAPI backend (Week 9)
running at localhost:8000. Real click-to-analyze map interface.
"""

import sys
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import streamlit as st
import requests
import folium
from streamlit_folium import st_folium

API_BASE_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="GeoVantage", layout="wide")
st.title("GeoVantage — Real-Data Location Intelligence")
st.caption(
    "Every number in this report is traceable to real OpenStreetMap data — "
    "actual competitor counts, real street-network walking distance, and "
    "verifiable market-gap analysis. No synthetic scoring, no fake labels."
)

if "latitude" not in st.session_state:
    st.session_state.latitude = 11.0168
if "longitude" not in st.session_state:
    st.session_state.longitude = 76.9558
if "last_report" not in st.session_state:
    st.session_state.last_report = None

col_map, col_controls = st.columns([2, 1])

with col_map:
    st.subheader("Click a location on the map")
    m = folium.Map(
        location=[st.session_state.latitude, st.session_state.longitude],
        zoom_start=14,
    )
    folium.Marker(
        [st.session_state.latitude, st.session_state.longitude],
        tooltip="Selected location",
        icon=folium.Icon(color="red"),
    ).add_to(m)

    map_data = st_folium(m, height=500, width=700, key="main_map")

    if map_data and map_data.get("last_clicked"):
        clicked_lat = map_data["last_clicked"]["lat"]
        clicked_lon = map_data["last_clicked"]["lng"]
        if (clicked_lat != st.session_state.latitude or
                clicked_lon != st.session_state.longitude):
            st.session_state.latitude = clicked_lat
            st.session_state.longitude = clicked_lon
            st.session_state.last_report = None
            st.rerun()

with col_controls:
    st.subheader("Business Settings")

    business_type = st.selectbox(
        "What are you planning to open?",
        ["tea_shop", "pharmacy", "bakery"],
        format_func=lambda x: x.replace("_", " ").title(),
    )

    walk_minutes = st.slider("Walking time to consider (minutes)", 5, 20, 10)

    st.write(f"**Selected:** {st.session_state.latitude:.5f}, {st.session_state.longitude:.5f}")

    if st.button("Analyze This Location", type="primary"):
        with st.spinner(
            "Analyzing real map data — this may take up to 2 minutes for "
            "a new area (downloading real street network data)..."
        ):
            try:
                response = requests.post(
                    f"{API_BASE_URL}/analyze",
                    json={
                        "latitude": st.session_state.latitude,
                        "longitude": st.session_state.longitude,
                        "business_type": business_type,
                        "walk_minutes": walk_minutes,
                    },
                    timeout=300,
                )
                if response.status_code == 200:
                    st.session_state.last_report = response.json()
                else:
                    st.error(f"API error: {response.status_code} — {response.text}")
            except requests.exceptions.ConnectionError:
                st.error(
                    "Could not connect to the backend API. "
                    "Make sure it's running: `uvicorn app.api.main:app --reload`"
                )
            except requests.exceptions.Timeout:
                st.error("Request timed out. The backend is still running this analysis server-side — check the uvicorn terminal for progress.")

if st.session_state.last_report:
    report = st.session_state.last_report
    st.divider()
    st.subheader("Analysis Results")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Competitors (500m)", report["competitor_count"])
    col2.metric("Walkable Anchors", report["walkable_anchor_count"])
    col3.metric(
        "Walkshed Area",
        f"{report['walkshed_area_km2']} km²" if report["walkshed_area_km2"] else "N/A"
    )
    col4.metric("Market Verdict", report["market_verdict"])

    st.text_area("Full Report", report["narrative"], height=280)
 