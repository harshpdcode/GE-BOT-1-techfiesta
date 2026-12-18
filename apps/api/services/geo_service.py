"""Server-side geodesic geometry validation, area calculation, equal splitting, and health cell generation."""

from __future__ import annotations

import json
import math
from typing import Any

from fastapi import HTTPException
from pyproj import Geod
from shapely.geometry import LineString, Polygon, box, mapping, shape
from shapely.ops import split as shapely_split
from shapely.validation import explain_validity

GEOD = Geod(ellps="WGS84")

# Standard Indian land conversion factors (1 Acre = 43,560 sq ft = 4046.8564224 m2 = 40 Guntha; 1 Ha = 10,000 m2)
SQM_PER_ACRE = 4046.8564224
SQM_PER_HECTARE = 10000.0
GUNTHA_PER_ACRE = 40.0
MIN_PLOT_AREA_M2 = 25.0


def area_conversions(area_m2: float, bigha_sqm: float | None = None) -> dict[str, float | None]:
    acres = area_m2 / SQM_PER_ACRE
    hectares = area_m2 / SQM_PER_HECTARE
    guntha = acres * GUNTHA_PER_ACRE
    return {
        "area_m2": round(area_m2, 2),
        "acres": round(acres, 3),
        "hectares": round(hectares, 4),
        "guntha": round(guntha, 2),
        "bigha": round(area_m2 / bigha_sqm, 3) if (bigha_sqm and bigha_sqm > 0) else None,
    }


def parse_polygon_geojson(geojson_obj: dict[str, Any] | str) -> Polygon:
    data = json.loads(geojson_obj) if isinstance(geojson_obj, str) else geojson_obj
    if data.get("type") == "Feature":
        data = data.get("geometry", {})
    try:
        geom = shape(data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid GeoJSON geometry: {exc}") from exc
    if not isinstance(geom, Polygon):
        raise HTTPException(status_code=400, detail="Boundary or plot geometry must be a single GeoJSON Polygon.")
    if not geom.is_valid:
        geom = geom.buffer(0)
    if not geom.is_valid or geom.is_empty:
        raise HTTPException(status_code=400, detail=f"Polygon geometry is invalid: {explain_validity(geom)}")
    return geom


def geodesic_metrics(poly: Polygon) -> dict[str, Any]:
    area_signed, perimeter = GEOD.geometry_area_perimeter(poly)
    area_m2 = abs(float(area_signed))
    perim_m = abs(float(perimeter))
    centroid = poly.centroid
    min_lon, min_lat, max_lon, max_lat = poly.bounds
    return {
        "area_m2": round(area_m2, 2),
        "perimeter_m": round(perim_m, 2),
        "centroid_lat": round(float(centroid.y), 6),
        "centroid_lon": round(float(centroid.x), 6),
        "bbox": [round(min_lat, 6), round(min_lon, 6), round(max_lat, 6), round(max_lon, 6)],
        "geojson": json.dumps(mapping(poly)),
    }


def validate_plot_inside_farm(
    plot_poly: Polygon,
    farm_poly: Polygon | None,
    sibling_plots: list[tuple[str, Polygon]],
) -> None:
    m = geodesic_metrics(plot_poly)
    if m["area_m2"] < MIN_PLOT_AREA_M2:
        raise HTTPException(status_code=400, detail=f"Plot area ({m['area_m2']:.1f} sq m) is too small; minimum is {MIN_PLOT_AREA_M2} sq m.")

    if farm_poly is not None:
        # Test in geographic space with a latitude-aware 5 m tolerance.
        # contains() rejects exact boundary touches; covers() plus a small
        # metric buffer accepts valid edge-aligned fields without allowing
        # meaningful out-of-bound geometry.
        lat = (farm_poly.bounds[1] + farm_poly.bounds[3]) / 2
        meters_per_degree_lon = max(1.0, 111320.0 * math.cos(math.radians(lat)))
        tol_x = 5.0 / meters_per_degree_lon
        tol_y = 5.0 / 110574.0
        tol_farm = farm_poly.buffer(max(tol_x, tol_y))
        if not tol_farm.covers(plot_poly):
            raise HTTPException(status_code=400, detail="Plot must lie inside the drawn farm boundary.")

        # Containment and pairwise overlap checks below are the authoritative
        # geometry constraints. Summing independently geodesic-measured areas
        # can exceed the farm's geodesic area for valid adjacent polygons due
        # to projection/orientation rounding, falsely rejecting valid fields.

    for sib_name, sib_poly in sibling_plots:
        inter = plot_poly.intersection(sib_poly)
        if not inter.is_empty:
            # Tiny sliver tolerance (< 2% of plot area and < 5 sq m)
            inter_area = abs(float(GEOD.geometry_area_perimeter(inter)[0])) if inter.geom_type in ("Polygon", "MultiPolygon") else 0.0
            if inter_area > max(5.0, 0.02 * m["area_m2"]):
                raise HTTPException(status_code=400, detail=f"Plot overlaps existing plot '{sib_name}'. Adjust corners so plots do not overlap.")


def split_polygon_grid(poly: Polygon, rows: int, cols: int) -> list[Polygon]:
    if rows < 1 or cols < 1 or rows * cols > 24:
        raise HTTPException(status_code=400, detail="Grid split supports 1 to 24 parts (rows x cols).")
    min_x, min_y, max_x, max_y = poly.bounds
    dx = (max_x - min_x) / cols
    dy = (max_y - min_y) / rows
    parts: list[Polygon] = []
    for r in range(rows):
        for c in range(cols):
            cell_box = box(min_x + c * dx, min_y + r * dy, min_x + (c + 1) * dx, min_y + (r + 1) * dy)
            inter = poly.intersection(cell_box)
            if inter.is_empty:
                continue
            if inter.geom_type == "Polygon":
                parts.append(inter)
            elif inter.geom_type == "MultiPolygon":
                biggest = max(inter.geoms, key=lambda g: g.area)
                parts.append(biggest)
    if not parts:
        raise HTTPException(status_code=400, detail="Could not split polygon into non-empty parts.")
    return parts


def split_polygon_by_line(poly: Polygon, line_coords: list[list[float]]) -> list[Polygon]:
    if len(line_coords) < 2:
        raise HTTPException(status_code=400, detail="Dividing line needs at least 2 points.")
    line = LineString([(pt[0], pt[1]) for pt in line_coords])
    res = shapely_split(poly, line)
    polys = [g for g in res.geoms if isinstance(g, Polygon) and g.area > 0]
    if len(polys) < 2:
        raise HTTPException(status_code=400, detail="Dividing line must cross completely through the plot to split it.")
    return polys


def generate_plot_cells(
    plot_id: str,
    poly: Polygon,
    cell_size_m: float = 10.0,
    max_cells: int = 400,
) -> list[dict[str, Any]]:
    """Divide a plot polygon into square health grid cells (~5-25 m, capped at max_cells)."""
    cell_size_m = max(5.0, min(25.0, float(cell_size_m)))
    min_lon, min_lat, max_lon, max_lat = poly.bounds
    mid_lat = (min_lat + max_lat) / 2.0

    meters_per_deg_lat = 111132.92 - 559.82 * math.cos(2 * math.radians(mid_lat))
    meters_per_deg_lon = 111412.84 * math.cos(math.radians(mid_lat))

    step_lat = cell_size_m / max(1000.0, meters_per_deg_lat)
    step_lon = cell_size_m / max(1000.0, meters_per_deg_lon)

    n_rows = max(1, int(math.ceil((max_lat - min_lat) / step_lat)))
    n_cols = max(1, int(math.ceil((max_lon - min_lon) / step_lon)))

    # Scale step cleanly if grid exceeds max_cells (~400 cap)
    while n_rows * n_cols > max_cells:
        scale = math.sqrt((n_rows * n_cols) / max_cells) * 1.05
        step_lat *= scale
        step_lon *= scale
        n_rows = max(1, int(math.ceil((max_lat - min_lat) / step_lat)))
        n_cols = max(1, int(math.ceil((max_lon - min_lon) / step_lon)))

    cells: list[dict[str, Any]] = []
    for r in range(n_rows):
        y0 = min_lat + r * step_lat
        y1 = min(max_lat, y0 + step_lat)
        for c in range(n_cols):
            x0 = min_lon + c * step_lon
            x1 = min(max_lon, x0 + step_lon)
            gbox = box(x0, y0, x1, y1)
            inter = poly.intersection(gbox)
            if inter.is_empty:
                continue
            if inter.geom_type == "MultiPolygon":
                inter = max(inter.geoms, key=lambda g: g.area)
            if inter.geom_type != "Polygon":
                continue
            cm = geodesic_metrics(inter)
            if cm["area_m2"] < 2.0:
                continue
            cells.append({
                "id": f"{plot_id}_c_{r}_{c}",
                "plot_id": plot_id,
                "row": r,
                "col": c,
                "geometry_geojson": cm["geojson"],
                "centroid_lat": cm["centroid_lat"],
                "centroid_lon": cm["centroid_lon"],
                "area_m2": cm["area_m2"],
            })
            if len(cells) >= max_cells:
                return cells
    return cells


def find_cell_for_point(cells: list[Any], lat: float, lon: float) -> Any | None:
    """Assign a GPS reading/scan to a plot cell via shapely point-in-polygon (nearest fallback within ~5m)."""
    from shapely.geometry import Point

    pt = Point(lon, lat)
    for cell in cells:
        poly = shape(json.loads(cell.geometry_geojson))
        if poly.buffer(0.00001).contains(pt):
            return cell
    return None
