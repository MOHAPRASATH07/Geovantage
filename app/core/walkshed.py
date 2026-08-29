"""
app/core/walkshed.py

Compute real street-network walking isochrones around a point.

Replaces the straight-line "500m radius" assumption from Weeks 3-4 with an
actual Dijkstra shortest-path search over the OpenStreetMap road network.
This accounts for one-way streets, dead ends, rivers, gated communities,
highways — anything that changes what is genuinely walkable.

OSMnx 2.x notes:
  - Built-in `isochrones` was removed in the 2.x rewrite.
  - Recipe: graph_from_point -> add_edge_travel_times ->
            nx.single_source_dijkstra(..., cutoff=trip_time_s) ->
            convex-hull (or unary-union) over reachable node buffers.
  - All configuration goes through `ox.settings`.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterable

import networkx as nx
import osmnx as ox
from shapely.geometry import LineString, Point


# --- defaults -----------------------------------------------------------------

WALK_SPEED_KMH = 4.5              # average adult walking pace
NETWORK_BUFFER_M = 2000           # how big a graph we pull around the point
DEFAULT_NETWORK_TYPE = "walk"     # OSMnx network_type: includes footpaths
DEFAULT_TIMES_MIN: tuple[int, ...] = (5, 10, 15)
NODE_BUFFER_M = 10                # tiny buffer so node→polygon has area
GEOJSON_FILENAME = "walksheds.geojson"


# --- network download ---------------------------------------------------------

# Overpass mirrors to try in order if the primary is down
_OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def _configure_osmnx(endpoint_index: int = 0) -> None:
    """Make OSMnx behave nicely for repeated calls + slow networks."""
    ox.settings.use_cache = True
    ox.settings.requests_timeout = 30
    ox.settings.log_console = False
    ox.settings.overpass_url = _OVERPASS_ENDPOINTS[endpoint_index % len(_OVERPASS_ENDPOINTS)]


def download_walk_network(lat: float, lon: float, buffer_m: int = NETWORK_BUFFER_M) -> nx.MultiDiGraph:
    """
    Download the walkable street network within `buffer_m` of (lat, lon).
    Tries each Overpass mirror in turn if the primary times out.
    """
    last_err = None
    for i in range(len(_OVERPASS_ENDPOINTS)):
        _configure_osmnx(endpoint_index=i)
        print(f"Downloading street network within {buffer_m}m of ({lat}, {lon}) "
              f"[{_OVERPASS_ENDPOINTS[i % len(_OVERPASS_ENDPOINTS)]}]...")
        t0 = time.time()
        try:
            G = ox.graph_from_point(
                (lat, lon),
                dist=buffer_m,
                dist_type="network",
                network_type=DEFAULT_NETWORK_TYPE,
                simplify=True,
                retain_all=False,
            )
            G = ox.projection.project_graph(G, to_crs=None)
            ox.routing.add_edge_speeds(G)
            import networkx as nx
            nx.set_edge_attributes(G, WALK_SPEED_KMH, "speed_kph")
            ox.routing.add_edge_travel_times(G)
            elapsed = time.time() - t0
            print(f"Network downloaded: {G.number_of_nodes()} nodes, "
                  f"{G.number_of_edges()} edges  ({elapsed:.1f}s)")
            return G
        except Exception as e:
            last_err = e
            print(f"  Mirror failed: {e}")
            continue
    raise RuntimeError(f"All Overpass mirrors failed. Last error: {last_err}")


# --- isochrone construction ---------------------------------------------------

def _nearest_node(G: nx.MultiDiGraph, lat: float, lon: float) -> int:
    """
    Snap (lat, lon) onto the nearest node of G.

    G is already in a projected metres-CRS, but its nodes still carry
    `x`/`y` in those CRS units. We project (lat, lon) too and snap.
    """
    projected_pt = ox.projection.project_geometry(
        Point(lon, lat), crs="EPSG:4326", to_crs=G.graph["crs"]
    )
    x, y = projected_pt[0].x, projected_pt[0].y
    return ox.distance.nearest_nodes(G, X=x, Y=y)


def _reachable_nodes(G: nx.MultiDiGraph, source: int, trip_time_s: int) -> set[int]:
    """
    Dijkstra from `source` over edges with a `travel_time` attribute,
    stopping once cumulative travel time exceeds `trip_time_s`.

    Returns the set of node ids reachable within the budget.
    """
    # `single_source_dijkstra(..., cutoff=trip_time_s)` runs Dijkstra but
    # stops descending branches once their distance exceeds the cutoff.
    # The returned `paths` dict maps each reached target -> list of nodes
    # on its shortest path; union of all those paths = set of reached nodes.
    _, paths = nx.single_source_dijkstra(
        G,
        source=source,
        cutoff=trip_time_s,
        weight="travel_time",
    )
    reached: set[int] = {source}
    for path in paths.values():
        reached.update(path)
    return reached


def _reachable_subgraph(G: nx.MultiDiGraph, nodes: Iterable[int]) -> nx.MultiDiGraph:
    """Return the subgraph induced by `nodes` (nodes missing from G are dropped)."""
    node_set = set(G.nodes) & set(nodes)
    return G.subgraph(node_set).copy()


def _isochrone_polygon(G: nx.MultiDiGraph, nodes: set[int]) -> "object | None":
    """
    Build a single polygon describing the area reachable within the time
    budget. Uses the union of small node buffers, then takes the convex
    hull so the result is one simple polygon per time band (easier to
    render in geojson.io than thousands of overlapping circles).
    """
    from shapely.geometry import MultiPoint
    from shapely.ops import unary_union

    node_geoms = []
    for n in nodes:
        data = G.nodes[n]
        node_geoms.append(Point(data["x"], data["y"]).buffer(NODE_BUFFER_M))

    if not node_geoms:
        return None

    # unary_union is faster than looping pairwise
    unioned = unary_union(node_geoms)
    # Simplify with a convex hull — for a walkshed, the hull is a fine
    # visual approximation and keeps the output lightweight.
    return unioned.convex_hull


# --- public API ---------------------------------------------------------------

def generate_walksheds(
    lat: float,
    lon: float,
    travel_times_min: Iterable[int] = DEFAULT_TIMES_MIN,
    network_buffer_m: int = NETWORK_BUFFER_M,
    graph: nx.MultiDiGraph | None = None,
) -> list[dict]:
    """
    Generate one isochrone polygon per requested travel time.

    Returns a list (longest first) of dicts:
        {
          "minutes": 15,
          "trip_time_s": 900,
          "nodes_reached": 1234,
          "polygon": <shapely Polygon>,
        }

    Pass a pre-downloaded `graph` to skip the Overpass download entirely
    (useful when scoring many points in the same area).
    """
    G = graph if graph is not None else download_walk_network(lat, lon, buffer_m=network_buffer_m)
    source = _nearest_node(G, lat, lon)

    results: list[dict] = []
    # Compute longest first so shorter ones can be subsets of the same run.
    for minutes in sorted(travel_times_min, reverse=True):
        trip_time_s = minutes * 60
        nodes = _reachable_nodes(G, source, trip_time_s)
        polygon = _isochrone_polygon(G, nodes)
        area_m2 = polygon.area if polygon is not None else 0.0
        print(f"  {minutes:>2} min walk: {len(nodes)} nodes reached, "
              f"{int(area_m2):,} m² walkable area")
        results.append({
            "minutes": minutes,
            "trip_time_s": trip_time_s,
            "nodes_reached": len(nodes),
            "area_m2": area_m2,
            "polygon": polygon,
            "source_node": source,
            "crs": G.graph.get("crs"),  # CRS the polygon is in (projected metres)
        })

    return results


def walkshed_to_feature(result: dict, lat: float, lon: float) -> dict:
    """Turn one isochrone result into a GeoJSON Feature."""
    polygon = result["polygon"]
    if polygon is None:
        return {
            "type": "Feature",
            "properties": {
                "minutes": result["minutes"],
                "area_m2": 0,
                "fill": "#cccccc",
            },
            "geometry": {"type": "Polygon", "coordinates": []},
        }

    # geojson wants lon,lat order (not lat,lon)
    coords = [list(polygon.exterior.coords)]
    # Color by time band — green=5, amber=10, red=15.
    color = {5: "#2ecc71", 10: "#f39c12", 15: "#e74c3c"}.get(result["minutes"], "#3498db")

    return {
        "type": "Feature",
        "properties": {
            "minutes": result["minutes"],
            "area_m2": int(result["area_m2"]),
            "nodes_reached": result["nodes_reached"],
            "fill": color,
            "origin": [lon, lat],
        },
        "geometry": {"type": "Polygon", "coordinates": coords},
    }


def save_walksheds_geojson(
    results: list[dict],
    lat: float,
    lon: float,
    path: str | Path = GEOJSON_FILENAME,
) -> Path:
    """Write a FeatureCollection of all isochrone polygons to `path`."""
    out = Path(path).resolve()
    feature_collection = {
        "type": "FeatureCollection",
        "features": [walkshed_to_feature(r, lat, lon) for r in results],
    }
    out.write_text(json.dumps(feature_collection, indent=2))
    print(f"Saved to {out} — open at https://geojson.io to view it on a map")
    return out


# --- quick CLI ----------------------------------------------------------------

if __name__ == "__main__":
    import sys
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    LAT, LON = 11.0168, 76.9558  # Coimbatore
    results = generate_walksheds(LAT, LON, travel_times_min=[5, 10, 15])
    save_walksheds_geojson(results, LAT, LON)
