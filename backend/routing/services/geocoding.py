"""Geocoding service using Nominatim with Photon fallback and Django caching."""

import hashlib
import re
from typing import Optional

import requests
from django.core.cache import cache

USER_AGENT = "SpotterWeatherTruckRouting/1.0 (assessment-demo)"
COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class GeocodingError(Exception):
    """Raised when a location cannot be geocoded."""


def _cache_key(prefix: str, query: str) -> str:
    digest = hashlib.sha256(query.strip().lower().encode("utf-8")).hexdigest()[:24]
    return f"geo:{prefix}:{digest}"


def _parse_coordinates(query: str) -> Optional[dict]:
    match = COORD_RE.match(query)
    if not match:
        return None
    lat = float(match.group(1))
    lon = float(match.group(2))
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return {
            "label": f"{lat:.4f}, {lon:.4f}",
            "lat": lat,
            "lon": lon,
        }
    return None


def suggest_places(query: str, limit: int = 5) -> list[dict]:
    """Return autocomplete place suggestions for a partial query."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    coord = _parse_coordinates(cleaned)
    if coord:
        return [coord]

    key = _cache_key(f"suggest:{limit}", cleaned)
    cached = cache.get(key)
    if cached is not None:
        return cached

    results: list[dict] = []
    try:
        resp = requests.get(
            "https://photon.komoot.io/api/",
            params={"q": cleaned, "limit": limit, "lang": "en"},
            headers={"User-Agent": USER_AGENT},
            timeout=6,
        )
        if resp.ok:
            for feat in resp.json().get("features", []):
                coords = feat.get("geometry", {}).get("coordinates", [])
                props = feat.get("properties", {})
                if len(coords) < 2:
                    continue
                parts = [
                    props.get("name"),
                    props.get("city") or props.get("town") or props.get("village"),
                    props.get("state"),
                    props.get("country"),
                ]
                deduped = []
                for p in parts:
                    if p and p not in deduped:
                        deduped.append(p)
                label = ", ".join(deduped) if deduped else f"{coords[1]:.4f}, {coords[0]:.4f}"
                results.append({
                    "label": label,
                    "lat": float(coords[1]),
                    "lon": float(coords[0]),
                })
    except requests.RequestException:
        pass

    if not results:
        try:
            resp = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": cleaned, "format": "jsonv2", "limit": limit},
                headers={"User-Agent": USER_AGENT},
                timeout=6,
            )
            if resp.ok:
                for item in resp.json():
                    results.append({
                        "label": item.get("display_name", cleaned),
                        "lat": float(item["lat"]),
                        "lon": float(item["lon"]),
                    })
        except requests.RequestException:
            pass

    if results:
        cache.set(key, results, timeout=3600)
    return results


def geocode_place(query: str) -> dict:
    """Resolve a place name or 'lat, lon' string to {label, lat, lon}."""
    cleaned = query.strip()
    if not cleaned:
        raise GeocodingError("Location cannot be empty.")

    coord = _parse_coordinates(cleaned)
    if coord:
        return coord

    key = _cache_key("single", cleaned)
    cached = cache.get(key)
    if cached is not None:
        return cached

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": cleaned, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=8,
        )
        if resp.ok and resp.json():
            item = resp.json()[0]
            result = {
                "label": item.get("display_name", cleaned),
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
            }
            cache.set(key, result, timeout=3600)
            return result
    except requests.RequestException:
        pass

    suggestions = suggest_places(cleaned, limit=1)
    if suggestions:
        cache.set(key, suggestions[0], timeout=3600)
        return suggestions[0]

    raise GeocodingError(f"Could not find location: '{query}'")
