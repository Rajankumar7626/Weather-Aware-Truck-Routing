"""Weather risk classification and route recommendation engine."""

from dataclasses import dataclass
from typing import Iterable

RISK_LOW = "Low"
RISK_MODERATE = "Moderate"
RISK_HIGH = "High"
RISK_SEVERE = "Severe"
RISK_NO_TRAVEL = "No Travel"

RISK_SCORES = {
    RISK_LOW: 1,
    RISK_MODERATE: 2,
    RISK_HIGH: 3,
    RISK_SEVERE: 4,
    RISK_NO_TRAVEL: 5,
}

SCORE_TO_RISK = {score: label for label, score in RISK_SCORES.items()}


@dataclass(frozen=True)
class RiskAssessment:
    level: str
    score: int
    wind_risk: str
    rain_risk: str
    snow_risk: str
    load_adjusted: bool
    reasons: list[str]


def classify_wind(wind_mph: float) -> str:
    """Classify wind speed (mph) into a risk level."""
    if wind_mph >= 55:
        return RISK_NO_TRAVEL
    if wind_mph >= 45:
        return RISK_SEVERE
    if wind_mph >= 35:
        return RISK_HIGH
    if wind_mph >= 25:
        return RISK_MODERATE
    return RISK_LOW


def classify_rain(rain_in_hr: float) -> str:
    """Classify rainfall rate (in/hr) into a risk level."""
    if rain_in_hr > 1.00:
        return RISK_NO_TRAVEL
    if rain_in_hr >= 0.50:
        return RISK_SEVERE
    if rain_in_hr >= 0.25:
        return RISK_HIGH
    if rain_in_hr >= 0.10:
        return RISK_MODERATE
    return RISK_LOW


def classify_snow(snow_in_hr: float) -> str:
    """Classify snowfall rate (in/hr) into a risk level."""
    if snow_in_hr > 3.0:
        return RISK_NO_TRAVEL
    if snow_in_hr >= 2.0:
        return RISK_SEVERE
    if snow_in_hr >= 1.0:
        return RISK_HIGH
    if snow_in_hr >= 0.5:
        return RISK_MODERATE
    return RISK_LOW


def assess_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lbs: float,
) -> RiskAssessment:
    """Evaluate overall weather + load-weight risk at a single checkpoint."""
    wind_val = max(0.0, float(wind_mph or 0.0))
    rain_val = max(0.0, float(rain_in_hr or 0.0))
    snow_val = max(0.0, float(snow_in_hr or 0.0))
    load_val = max(0.0, float(load_weight_lbs or 0.0))

    wind_risk = classify_wind(wind_val)
    rain_risk = classify_rain(rain_val)
    snow_risk = classify_snow(snow_val)

    reasons: list[str] = []
    if wind_risk != RISK_LOW:
        reasons.append(f"Wind {wind_val:.1f} mph ({wind_risk})")
    if rain_risk != RISK_LOW:
        reasons.append(f"Rain {rain_val:.2f} in/hr ({rain_risk})")
    if snow_risk != RISK_LOW:
        reasons.append(f"Snow {snow_val:.2f} in/hr ({snow_risk})")

    base_score = max(
        RISK_SCORES[wind_risk],
        RISK_SCORES[rain_risk],
        RISK_SCORES[snow_risk],
    )

    load_score = base_score
    load_adjusted = False

    if wind_val >= 55:
        load_score = max(load_score, RISK_SCORES[RISK_NO_TRAVEL])
    elif 45 <= wind_val < 55 and load_val > 30000:
        if RISK_SCORES[RISK_NO_TRAVEL] > load_score:
            load_adjusted = True
        load_score = max(load_score, RISK_SCORES[RISK_NO_TRAVEL])
        reasons.append(
            f"Load {load_val:,.0f} lb (>30,000 lb) + {wind_val:.1f} mph wind -> No Travel"
        )
    elif 35 <= wind_val < 45 and load_val > 40000:
        if RISK_SCORES[RISK_SEVERE] > load_score:
            load_adjusted = True
        load_score = max(load_score, RISK_SCORES[RISK_SEVERE])
        reasons.append(
            f"Load {load_val:,.0f} lb (>40,000 lb) + {wind_val:.1f} mph wind -> Severe"
        )

    if not reasons:
        reasons.append("Clear conditions")

    final_level = SCORE_TO_RISK[load_score]
    return RiskAssessment(
        level=final_level,
        score=load_score,
        wind_risk=wind_risk,
        rain_risk=rain_risk,
        snow_risk=snow_risk,
        load_adjusted=load_adjusted,
        reasons=reasons,
    )


def summarize_route_risk(checkpoints: Iterable[dict], duration_seconds: float) -> dict:
    """Compute distance-by-risk breakdown and recommendation sort key for a route."""
    miles_by_level = {
        RISK_LOW: 0.0,
        RISK_MODERATE: 0.0,
        RISK_HIGH: 0.0,
        RISK_SEVERE: 0.0,
        RISK_NO_TRAVEL: 0.0,
    }
    scores: list[int] = []
    max_score = 1

    for cp in checkpoints:
        level = cp["risk"]["level"]
        score = cp["risk"]["score"]
        seg_miles = float(cp.get("segment_miles", 0.0))
        miles_by_level[level] += seg_miles
        scores.append(score)
        if score > max_score:
            max_score = score

    avg_risk = round(sum(scores) / len(scores), 3) if scores else 1.0

    return {
        "low_miles": round(miles_by_level[RISK_LOW], 1),
        "moderate_miles": round(miles_by_level[RISK_MODERATE], 1),
        "high_miles": round(miles_by_level[RISK_HIGH], 1),
        "severe_miles": round(miles_by_level[RISK_SEVERE], 1),
        "no_travel_miles": round(miles_by_level[RISK_NO_TRAVEL], 1),
        "avg_risk_score": avg_risk,
        "max_risk_level": SCORE_TO_RISK[max_score],
        "has_no_travel": miles_by_level[RISK_NO_TRAVEL] > 0,
        "duration_seconds": round(duration_seconds, 1),
    }


def rank_routes(routes: list[dict]) -> list[dict]:
    """
    Rank routes by preference:
      0. Fewest No Travel miles (impassable segments always lose to passable routes)
      1. Fewest Severe miles
      2. Fewest High miles
      3. Lowest average risk
      4. Shortest travel time
    Annotates each route with `rank`, `is_recommended`, and `recommendation_reason`.
    """
    def sort_key(route: dict) -> tuple:
        summary = route["summary"]
        return (
            summary["no_travel_miles"],
            summary["severe_miles"],
            summary["high_miles"],
            summary["avg_risk_score"],
            summary["duration_seconds"],
        )

    ordered = sorted(routes, key=sort_key)
    for idx, route in enumerate(ordered, start=1):
        s = route["summary"]
        route["rank"] = idx
        route["is_recommended"] = idx == 1
        if idx == 1:
            if s["has_no_travel"]:
                route["recommendation_reason"] = (
                    f"Best available option (contains {s['no_travel_miles']} No Travel mi — delay departure recommended)"
                )
            else:
                route["recommendation_reason"] = (
                    f"Recommended: {s['severe_miles']} Severe mi, {s['high_miles']} High mi, "
                    f"avg risk {s['avg_risk_score']:.2f}, {route['duration_text']}"
                )
        else:
            route["recommendation_reason"] = (
                f"Alternative #{idx}: {s['severe_miles']} Severe mi, {s['high_miles']} High mi, "
                f"avg risk {s['avg_risk_score']:.2f}"
            )
    return ordered
