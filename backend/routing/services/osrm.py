"""OSRM routing client and checkpoint sampler."""

from datetime import datetime, timedelta
import math
from typing import Optional

import requests

METERS_PER_MILE = 1609.344
OSRM_BASE = "https://router.project-osrm.org/route/v1/driving"


class RoutingError(Exception):
    """Raised when OSRM fails to produce routes."""


def _haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_miles = 3958.7613
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return 2 * r_miles * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def format_duration(seconds: float) -> str:
    total_mins = int(round(seconds / 60))
    hours, mins = divmod(total_mins, 60)
    if hours == 0:
        return f"{mins}m"
    return f"{hours}h {mins:02d}m"


def _query_osrm(coords: list[tuple[float, float]], alternatives: int = 3) -> list[dict]:
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    params = {
        "alternatives": str(alternatives) if len(coords) == 2 else "false",
        "steps": "false",
        "geometries": "geojson",
        "overview": "full",
        "annotations": "duration,distance",
    }
    resp = requests.get(f"{OSRM_BASE}/{coord_str}", params=params, timeout=15)
    if not resp.ok:
        raise RoutingError(f"OSRM returned HTTP {resp.status_code}")
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(data.get("message") or "No driving routes found between these locations.")
    return data["routes"]


def _route_signature(route: dict) -> tuple[float, float, float]:
    """Coarse signature (distance_mi, mid_lat, mid_lon) to deduplicate near-identical routes."""
    coords = route["geometry"]["coordinates"]
    mid = coords[len(coords) // 2]
    return (round(route["distance"] / METERS_PER_MILE, 0), round(mid[1], 1), round(mid[0], 1))


def _is_distinct(candidate: dict, existing: list[dict]) -> bool:
    c_coords = candidate["geometry"]["coordinates"]
    c_mid = c_coords[len(c_coords) // 2]
    c_dist = candidate["distance"] / METERS_PER_MILE
    for r in existing:
        r_coords = r["geometry"]["coordinates"]
        r_mid = r_coords[len(r_coords) // 2]
        r_dist = r["distance"] / METERS_PER_MILE
        mid_sep = _haversine_miles(c_mid[1], c_mid[0], r_mid[1], r_mid[0])
        if mid_sep < max(5.0, 0.04 * r_dist) and abs(c_dist - r_dist) < max(3.0, 0.03 * r_dist):
            return False
    return True


def fetch_three_routes(origin: dict, destination: dict) -> list[dict]:
    """Fetch up to 3 distinct driving routes from OSRM."""
    lat1, lon1 = origin["lat"], origin["lon"]
    lat2, lon2 = destination["lat"], destination["lon"]

    raw_routes = _query_osrm([(lat1, lon1), (lat2, lon2)], alternatives=3)
    routes: list[dict] = []
    for r in raw_routes:
        if _is_distinct(r, routes):
            routes.append(r)

    # If OSRM returned fewer than 3 alternatives, probe lateral via-waypoints
    if len(routes) < 3:
        mid_lat = (lat1 + lat2) / 2
        mid_lon = (lon1 + lon2) / 2
        d_lat = lat2 - lat1
        d_lon = lon2 - lon1
        # Perpendicular vector
        for scale in (0.14, -0.14, 0.25, -0.25):
            if len(routes) >= 3:
                break
            via_lat = mid_lat + (-d_lon) * scale
            via_lon = mid_lon + d_lat * scale
            if not (-85 <= via_lat <= 85 and -180 <= via_lon <= 180):
                continue
            try:
                detours = _query_osrm([(lat1, lon1), (via_lat, via_lon), (lat2, lon2)], alternatives=1)
                for d in detours:
                    if _is_distinct(d, routes):
                        routes.append(d)
                        break
            except RoutingError:
                continue

    return routes[:3]


def _extract_leg_arrays(route: dict) -> tuple[list[float], list[float]]:
    """Flatten per-segment distance (m) and duration (s) annotations across all legs."""
    distances: list[float] = []
    durations: list[float] = []
    for leg in route.get("legs", []):
        ann = leg.get("annotation") or {}
        distances.extend(ann.get("distance") or [])
        durations.extend(ann.get("duration") or [])
    return distances, durations


def sample_route_checkpoints(
    route: dict,
    interval_miles: int,
    departure_dt: datetime,
) -> list[dict]:
    """
    Sample checkpoints along a route every `interval_miles` (plus origin and destination),
    computing exact interpolated coordinates and estimated arrival times (ETA).
    """
    coords = route["geometry"]["coordinates"]  # [[lon, lat], ...]
    seg_distances, seg_durations = _extract_leg_arrays(route)

    # Fallback if OSRM annotations are missing
    if len(seg_distances) != len(coords) - 1 or len(seg_durations) != len(coords) - 1:
        total_dist = float(route["distance"])
        total_dur = float(route["duration"])
        seg_distances = []
        seg_durations = []
        raw_lengths = [
            _haversine_miles(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0]) * METERS_PER_MILE
            for i in range(len(coords) - 1)
        ]
        raw_sum = sum(raw_lengths) or 1.0
        for length in raw_lengths:
            frac = length / raw_sum
            seg_distances.append(total_dist * frac)
            seg_durations.append(total_dur * frac)

    # Build cumulative distance (miles) and duration (seconds) at each vertex
    cum_miles: list[float] = [0.0]
    cum_secs: list[float] = [0.0]
    for d_m, t_s in zip(seg_distances, seg_durations):
        cum_miles.append(cum_miles[-1] + d_m / METERS_PER_MILE)
        cum_secs.append(cum_secs[-1] + t_s)

    total_miles = cum_miles[-1]
    targets: list[float] = [0.0]
    m = float(interval_miles)
    while m < total_miles - 0.5:
        targets.append(m)
        m += float(interval_miles)
    if total_miles > 0.05:
        targets.append(total_miles)

    checkpoints: list[dict] = []
    seg_idx = 0
    prev_mile = 0.0

    for idx, target_mile in enumerate(targets):
        while seg_idx < len(cum_miles) - 2 and cum_miles[seg_idx + 1] < target_mile:
            seg_idx += 1

        start_m = cum_miles[seg_idx]
        end_m = cum_miles[seg_idx + 1]
        span_m = end_m - start_m
        t = (target_mile - start_m) / span_m if span_m > 1e-9 else 0.0
        t = max(0.0, min(1.0, t))

        lon1, lat1 = coords[seg_idx]
        lon2, lat2 = coords[seg_idx + 1]
        lon = lon1 + (lon2 - lon1) * t
        lat = lat1 + (lat2 - lat1) * t

        elapsed_secs = cum_secs[seg_idx] + (cum_secs[seg_idx + 1] - cum_secs[seg_idx]) * t
        eta_dt = departure_dt + timedelta(seconds=elapsed_secs)
        segment_miles = max(0.0, target_mile - prev_mile)
        prev_mile = target_mile

        checkpoints.append({
            "index": idx,
            "mile_marker": round(target_mile, 1),
            "segment_miles": round(segment_miles, 2),
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "elapsed_seconds": round(elapsed_secs, 1),
            "eta_iso": eta_dt.isoformat(),
        })

    return checkpoints
