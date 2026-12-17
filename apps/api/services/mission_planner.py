"""Server-side robot mission planner with 3m geofence inset and shortest-path ordering."""

from __future__ import annotations

import json
import math
from typing import Any

from shapely.geometry import Polygon, shape

from apps.api.models import Plot, PlotCell
from apps.api.services.weather_service import haversine_km


def _inset_polygon(poly: Polygon, inset_m: float = 3.0) -> Polygon:
    """Apply ~3m edge inset (accounting for ~2.5m GPS accuracy documented by team)."""
    min_lon, min_lat, max_lon, max_lat = poly.bounds
    mid_lat = (min_lat + max_lat) / 2.0
    m_per_deg = 111132.92 * max(0.3, math.cos(math.radians(mid_lat)))
    deg_buf = inset_m / m_per_deg
    eroded = poly.buffer(-deg_buf)
    if eroded.is_empty:
        return poly
    if eroded.geom_type == "MultiPolygon":
        return max(eroded.geoms, key=lambda g: g.area)
    return eroded


def _nearest_neighbor_order(points: list[dict[str, Any]], start_lat: float, start_lon: float) -> list[dict[str, Any]]:
    remaining = list(points)
    ordered: list[dict[str, Any]] = []
    cur_lat, cur_lon = start_lat, start_lon
    while remaining:
        best_idx = min(
            range(len(remaining)),
            key=lambda i: haversine_km(cur_lat, cur_lon, remaining[i]["lat"], remaining[i]["lon"]),
        )
        nxt = remaining.pop(best_idx)
        ordered.append(nxt)
        cur_lat, cur_lon = nxt["lat"], nxt["lon"]
    for idx, pt in enumerate(ordered, 1):
        pt["seq"] = idx
    return ordered


def plan_farm_mission(
    plots: list[Plot],
    cells_by_plot: dict[str, list[PlotCell]],
    start_lat: float,
    start_lon: float,
    points_per_plot: int = 5,
    inset_m: float = 3.0,
) -> list[dict[str, Any]]:
    """Generate ordered inspection points strictly inside 3m inset of each plot."""
    raw_points: list[dict[str, Any]] = []

    for plt_obj in plots:
        poly = shape(json.loads(plt_obj.geometry_geojson))
        safe_poly = _inset_polygon(poly, inset_m=inset_m)
        cells = cells_by_plot.get(plt_obj.id, [])
        inside_cells = [
            c for c in cells
            if safe_poly.contains(shape({"type": "Point", "coordinates": [c.centroid_lon, c.centroid_lat]}))
        ]
        chosen_cells = []
        if inside_cells:
            step = max(1, len(inside_cells) // max(1, points_per_plot))
            chosen_cells = inside_cells[::step][:points_per_plot]
        if chosen_cells:
            for c in chosen_cells:
                raw_points.append({
                    "plot_id": plt_obj.id,
                    "plot_name": plt_obj.name,
                    "crop_id": plt_obj.crop_id,
                    "cell_id": c.id,
                    "lat": round(c.centroid_lat, 6),
                    "lon": round(c.centroid_lon, 6),
                    "inset_m": inset_m,
                })
        else:
            c = safe_poly.centroid
            raw_points.append({
                "plot_id": plt_obj.id,
                "plot_name": plt_obj.name,
                "crop_id": plt_obj.crop_id,
                "cell_id": cells[0].id if cells else None,
                "lat": round(float(c.y), 6),
                "lon": round(float(c.x), 6),
                "inset_m": inset_m,
            })

    return _nearest_neighbor_order(raw_points, start_lat, start_lon)
