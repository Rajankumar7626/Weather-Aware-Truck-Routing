"""Open-Meteo hourly weather fetcher, ETA matcher, and 0-48h corridor heatmap builder."""

from datetime import datetime, timedelta, timezone
import math
from typing import Iterable

import requests

from .risk import assess_checkpoint_risk

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
BATCH_SIZE = 50


class WeatherError(Exception):
    """Raised when Open-Meteo weather data cannot be retrieved."""


def _parse_utc(dt_str: str) -> datetime:
    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_open_meteo_chunk(points: list[tuple[float, float]], forecast_days: int = 7) -> list[dict]:
    if not points:
        return []
    lats = ",".join(f"{lat:.4f}" for lat, _ in points)
    lons = ",".join(f"{lon:.4f}" for _, lon in points)
    params = {
        "latitude": lats,
        "longitude": lons,
        "hourly": "wind_speed_10m,rain,snowfall,precipitation,temperature_2m,weather_code",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "temperature_unit": "fahrenheit",
        "timezone": "UTC",
        "forecast_days": forecast_days,
    }
    resp = requests.get(OPEN_METEO_URL, params=params, timeout=15)
    if not resp.ok:
        raise WeatherError(f"Open-Meteo returned HTTP {resp.status_code}")
    payload = resp.json()
    if isinstance(payload, dict):
        if payload.get("error"):
            raise WeatherError(payload.get("reason") or "Open-Meteo API error")
        return [payload]
    if isinstance(payload, list):
        return payload
    raise WeatherError("Unexpected Open-Meteo response format")


def fetch_hourly_forecasts(
    points: list[tuple[float, float]],
    forecast_days: int = 7,
) -> list[dict]:
    """Fetch hourly weather forecasts for a list of (lat, lon) points in batches."""
    results: list[dict] = []
    for i in range(0, len(points), BATCH_SIZE):
        chunk = points[i : i + BATCH_SIZE]
        results.extend(_fetch_open_meteo_chunk(chunk, forecast_days=forecast_days))
    return results


def _find_hour_index(times: list[str], target_dt: datetime) -> int:
    """Return index of closest hourly timestamp in Open-Meteo's ISO8601 UTC time list."""
    if not times:
        return 0
    target_utc = target_dt.astimezone(timezone.utc)
    # Round to nearest hour
    if target_utc.minute >= 30:
        target_utc = (target_utc + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    else:
        target_utc = target_utc.replace(minute=0, second=0, microsecond=0)

    target_key = target_utc.strftime("%Y-%m-%dT%H:00")
    try:
        return times.index(target_key)
    except ValueError:
        first_dt = _parse_utc(times[0])
        diff_hours = int(round((target_utc - first_dt).total_seconds() / 3600))
        return max(0, min(len(times) - 1, diff_hours))


def _extract_hour_values(hourly: dict, idx: int) -> dict:
    def _val(key: str, default: float = 0.0) -> float:
        arr = hourly.get(key) or []
        if 0 <= idx < len(arr) and arr[idx] is not None:
            return float(arr[idx])
        return default

    return {
        "wind_mph": round(_val("wind_speed_10m"), 1),
        "rain_in_hr": round(_val("rain"), 3),
        "snow_in_hr": round(_val("snowfall"), 3),
        "precip_in_hr": round(_val("precipitation"), 3),
        "temp_f": round(_val("temperature_2m", 50.0), 1),
        "weather_code": int(_val("weather_code", 0)),
    }


def enrich_checkpoints_with_weather(
    checkpoints: list[dict],
    forecasts: list[dict],
    load_weight_lbs: float,
) -> list[dict]:
    """Attach ETA-matched weather and risk assessment to each checkpoint."""
    enriched: list[dict] = []
    for cp, fc in zip(checkpoints, forecasts):
        hourly = fc.get("hourly") or {}
        times = hourly.get("time") or []
        eta_dt = _parse_utc(cp["eta_iso"])
        idx = _find_hour_index(times, eta_dt)
        wx = _extract_hour_values(hourly, idx)
        risk = assess_checkpoint_risk(
            wind_mph=wx["wind_mph"],
            rain_in_hr=wx["rain_in_hr"],
            snow_in_hr=wx["snow_in_hr"],
            load_weight_lbs=load_weight_lbs,
        )
        enriched.append({
            **cp,
            "weather": wx,
            "risk": {
                "level": risk.level,
                "score": risk.score,
                "wind_risk": risk.wind_risk,
                "rain_risk": risk.rain_risk,
                "snow_risk": risk.snow_risk,
                "load_adjusted": risk.load_adjusted,
                "reasons": risk.reasons,
            },
        })
    return enriched


def select_corridor_points(
    routes_checkpoints: Iterable[list[dict]],
    max_points: int = 75,
    min_separation_deg: float = 0.22,
) -> list[tuple[float, float]]:
    """Select well-distributed corridor points across all candidate routes for the 0-48h heatmap."""
    selected: list[tuple[float, float]] = []
    for cps in routes_checkpoints:
        for cp in cps:
            lat, lon = cp["lat"], cp["lon"]
            too_close = any(
                math.hypot(lat - s_lat, lon - s_lon) < min_separation_deg
                for s_lat, s_lon in selected
            )
            if not too_close:
                selected.append((lat, lon))
                if len(selected) >= max_points:
                    return selected
    return selected


def build_corridor_heatmap(
    corridor_points: list[tuple[float, float]],
    forecasts: list[dict],
    departure_dt: datetime,
    load_weight_lbs: float,
    hours: int = 49,
) -> dict:
    """
    Build compact 0-48h hourly heatmap series for each corridor point.
    Frontend scrubs `hourOffset` (0..48) in memory at 60fps with zero extra API calls.
    """
    base_utc = departure_dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hour_labels = [
        (base_utc + timedelta(hours=h)).isoformat()
        for h in range(hours)
    ]

    points_payload: list[dict] = []
    for (lat, lon), fc in zip(corridor_points, forecasts):
        hourly = fc.get("hourly") or {}
        times = hourly.get("time") or []
        start_idx = _find_hour_index(times, base_utc)

        risks: list[int] = []
        winds: list[float] = []
        rains: list[float] = []
        snows: list[float] = []

        for h in range(hours):
            idx = min(len(times) - 1, start_idx + h) if times else 0
            wx = _extract_hour_values(hourly, idx)
            assessment = assess_checkpoint_risk(
                wind_mph=wx["wind_mph"],
                rain_in_hr=wx["rain_in_hr"],
                snow_in_hr=wx["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            risks.append(assessment.score)
            winds.append(wx["wind_mph"])
            rains.append(wx["rain_in_hr"])
            snows.append(wx["snow_in_hr"])

        points_payload.append({
            "lat": lat,
            "lon": lon,
            "risk": risks,
            "wind": winds,
            "rain": rains,
            "snow": snows,
        })

    return {
        "hours": hours,
        "hour_labels": hour_labels,
        "points": points_payload,
    }
