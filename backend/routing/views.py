"""REST API views for weather-aware truck routing."""

from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services.geocoding import GeocodingError, geocode_place, suggest_places
from .services.osrm import (
    METERS_PER_MILE,
    RoutingError,
    fetch_three_routes,
    format_duration,
    sample_route_checkpoints,
)
from .services.risk import rank_routes, summarize_route_risk
from .services.weather import (
    WeatherError,
    build_corridor_heatmap,
    enrich_checkpoints_with_weather,
    fetch_hourly_forecasts,
    select_corridor_points,
)

VALID_INTERVALS = {10, 25, 50}


@api_view(["GET"])
def health_check(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode_suggest(request):
    query = request.query_params.get("q", "")
    suggestions = suggest_places(query, limit=5)
    return Response({"results": suggestions})


@api_view(["POST"])
def analyze_routes(request):
    data = request.data or {}
    origin_q = str(data.get("origin", "")).strip()
    dest_q = str(data.get("destination", "")).strip()

    if not origin_q or not dest_q:
        return Response(
            {"error": "Both origin and destination are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        interval_miles = int(data.get("interval_miles", 25))
    except (TypeError, ValueError):
        return Response(
            {"error": "interval_miles must be 10, 25, or 50."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if interval_miles not in VALID_INTERVALS:
        return Response(
            {"error": "interval_miles must be 10, 25, or 50."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        load_weight = float(data.get("load_weight", 0))
    except (TypeError, ValueError):
        return Response(
            {"error": "load_weight must be a valid number in pounds."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if load_weight < 0 or load_weight > 200000:
        return Response(
            {"error": "load_weight must be between 0 and 200,000 lbs."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    dep_raw = str(data.get("departure_time", "")).strip()
    if not dep_raw:
        departure_dt = datetime.now(timezone.utc)
    else:
        try:
            departure_dt = datetime.fromisoformat(dep_raw.replace("Z", "+00:00"))
            if departure_dt.tzinfo is None:
                departure_dt = departure_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return Response(
                {"error": "Invalid departure_time format. Use ISO 8601."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    try:
        origin = geocode_place(origin_q)
        destination = geocode_place(dest_q)
    except GeocodingError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    try:
        osrm_routes = fetch_three_routes(origin, destination)
    except RoutingError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    # Sample checkpoints for each route
    sampled_per_route: list[list[dict]] = [
        sample_route_checkpoints(r, interval_miles, departure_dt)
        for r in osrm_routes
    ]

    # Select corridor points for the 0-48h heatmap
    corridor_points = select_corridor_points(sampled_per_route, max_points=75)

    # Batch-fetch weather for all checkpoints + corridor points together
    all_points: list[tuple[float, float]] = []
    route_slices: list[tuple[int, int]] = []
    for cps in sampled_per_route:
        start = len(all_points)
        all_points.extend((cp["lat"], cp["lon"]) for cp in cps)
        route_slices.append((start, len(all_points)))

    corridor_start = len(all_points)
    all_points.extend(corridor_points)

    try:
        all_forecasts = fetch_hourly_forecasts(all_points, forecast_days=7)
    except WeatherError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    routes_payload: list[dict] = []
    for idx, (raw_route, cps, (s_idx, e_idx)) in enumerate(
        zip(osrm_routes, sampled_per_route, route_slices)
    ):
        route_forecasts = all_forecasts[s_idx:e_idx]
        enriched_cps = enrich_checkpoints_with_weather(cps, route_forecasts, load_weight)
        duration_secs = float(raw_route["duration"])
        distance_miles = round(float(raw_route["distance"]) / METERS_PER_MILE, 1)
        summary = summarize_route_risk(enriched_cps, duration_secs)

        routes_payload.append({
            "id": f"route-{idx + 1}",
            "name": f"Route {idx + 1}",
            "distance_miles": distance_miles,
            "duration_seconds": round(duration_secs, 1),
            "duration_text": format_duration(duration_secs),
            "eta_iso": enriched_cps[-1]["eta_iso"] if enriched_cps else departure_dt.isoformat(),
            "geometry": raw_route["geometry"],
            "checkpoints": enriched_cps,
            "summary": summary,
        })

    ranked_routes = rank_routes(routes_payload)
    corridor_forecasts = all_forecasts[corridor_start:]
    heatmap = build_corridor_heatmap(
        corridor_points=corridor_points,
        forecasts=corridor_forecasts,
        departure_dt=departure_dt,
        load_weight_lbs=load_weight,
        hours=49,
    )

    return Response({
        "origin": origin,
        "destination": destination,
        "departure_time": departure_dt.isoformat(),
        "load_weight": load_weight,
        "interval_miles": interval_miles,
        "routes": ranked_routes,
        "recommended_route_id": ranked_routes[0]["id"] if ranked_routes else None,
        "corridor_heatmap": heatmap,
    })
