from datetime import datetime, timezone
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from .services.osrm import METERS_PER_MILE, sample_route_checkpoints
from .services.risk import (
    RISK_HIGH,
    RISK_LOW,
    RISK_MODERATE,
    RISK_NO_TRAVEL,
    RISK_SEVERE,
    assess_checkpoint_risk,
    rank_routes,
)


class RiskClassificationTests(TestCase):
    def test_wind_thresholds(self):
        self.assertEqual(assess_checkpoint_risk(24.9, 0, 0, 20000).level, RISK_LOW)
        self.assertEqual(assess_checkpoint_risk(25.0, 0, 0, 20000).level, RISK_MODERATE)
        self.assertEqual(assess_checkpoint_risk(34.9, 0, 0, 20000).level, RISK_MODERATE)
        self.assertEqual(assess_checkpoint_risk(35.0, 0, 0, 20000).level, RISK_HIGH)
        self.assertEqual(assess_checkpoint_risk(45.0, 0, 0, 20000).level, RISK_SEVERE)
        self.assertEqual(assess_checkpoint_risk(55.0, 0, 0, 0).level, RISK_NO_TRAVEL)

    def test_rain_thresholds(self):
        self.assertEqual(assess_checkpoint_risk(0, 0.09, 0, 10000).level, RISK_LOW)
        self.assertEqual(assess_checkpoint_risk(0, 0.10, 0, 10000).level, RISK_MODERATE)
        self.assertEqual(assess_checkpoint_risk(0, 0.25, 0, 10000).level, RISK_HIGH)
        self.assertEqual(assess_checkpoint_risk(0, 0.50, 0, 10000).level, RISK_SEVERE)
        self.assertEqual(assess_checkpoint_risk(0, 1.00, 0, 10000).level, RISK_SEVERE)
        self.assertEqual(assess_checkpoint_risk(0, 1.01, 0, 10000).level, RISK_NO_TRAVEL)

    def test_snow_thresholds(self):
        self.assertEqual(assess_checkpoint_risk(0, 0, 0.49, 10000).level, RISK_LOW)
        self.assertEqual(assess_checkpoint_risk(0, 0, 0.50, 10000).level, RISK_MODERATE)
        self.assertEqual(assess_checkpoint_risk(0, 0, 1.00, 10000).level, RISK_HIGH)
        self.assertEqual(assess_checkpoint_risk(0, 0, 2.00, 10000).level, RISK_SEVERE)
        self.assertEqual(assess_checkpoint_risk(0, 0, 3.00, 10000).level, RISK_SEVERE)
        self.assertEqual(assess_checkpoint_risk(0, 0, 3.01, 10000).level, RISK_NO_TRAVEL)

    def test_load_weight_rules(self):
        # 45-54 mph + >30,000 lb -> No Travel
        light = assess_checkpoint_risk(48, 0, 0, 30000)
        heavy = assess_checkpoint_risk(48, 0, 0, 30001)
        self.assertEqual(light.level, RISK_SEVERE)
        self.assertFalse(light.load_adjusted)
        self.assertEqual(heavy.level, RISK_NO_TRAVEL)
        self.assertTrue(heavy.load_adjusted)

        # 35-44 mph + >40,000 lb -> Severe
        med_load = assess_checkpoint_risk(38, 0, 0, 40000)
        heavy_load = assess_checkpoint_risk(38, 0, 0, 40001)
        self.assertEqual(med_load.level, RISK_HIGH)
        self.assertFalse(med_load.load_adjusted)
        self.assertEqual(heavy_load.level, RISK_SEVERE)
        self.assertTrue(heavy_load.load_adjusted)


class RouteRankingTests(TestCase):
    def test_recommendation_tie_breakers(self):
        r1 = {
            "id": "r1",
            "duration_text": "5h 00m",
            "summary": {
                "no_travel_miles": 0,
                "severe_miles": 25.0,
                "high_miles": 0.0,
                "avg_risk_score": 1.4,
                "duration_seconds": 18000,
                "has_no_travel": False,
            },
        }
        r2 = {
            "id": "r2",
            "duration_text": "6h 00m",
            "summary": {
                "no_travel_miles": 0,
                "severe_miles": 0.0,
                "high_miles": 50.0,
                "avg_risk_score": 1.8,
                "duration_seconds": 21600,
                "has_no_travel": False,
            },
        }
        r3 = {
            "id": "r3",
            "duration_text": "6h 30m",
            "summary": {
                "no_travel_miles": 0,
                "severe_miles": 0.0,
                "high_miles": 25.0,
                "avg_risk_score": 1.9,
                "duration_seconds": 23400,
                "has_no_travel": False,
            },
        }
        ranked = rank_routes([r1, r2, r3])
        self.assertEqual([r["id"] for r in ranked], ["r3", "r2", "r1"])
        self.assertTrue(ranked[0]["is_recommended"])


class CheckpointSamplingTests(TestCase):
    def test_sample_checkpoints_every_25_miles(self):
        # 60-mile straight line with 2 segments of 30 miles each, 3600s total
        route = {
            "distance": 60 * METERS_PER_MILE,
            "duration": 3600.0,
            "geometry": {
                "type": "LineString",
                "coordinates": [[-90.0, 40.0], [-89.5, 40.0], [-89.0, 40.0]],
            },
            "legs": [
                {
                    "annotation": {
                        "distance": [30 * METERS_PER_MILE, 30 * METERS_PER_MILE],
                        "duration": [1800.0, 1800.0],
                    }
                }
            ],
        }
        dep = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
        cps = sample_route_checkpoints(route, interval_miles=25, departure_dt=dep)
        markers = [cp["mile_marker"] for cp in cps]
        self.assertEqual(markers, [0.0, 25.0, 50.0, 60.0])
        self.assertEqual(cps[0]["elapsed_seconds"], 0.0)
        self.assertEqual(cps[-1]["elapsed_seconds"], 3600.0)


class AnalyzeRoutesAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_validation_errors(self):
        res = self.client.post("/api/routes/analyze/", {}, format="json")
        self.assertEqual(res.status_code, 400)

        res = self.client.post(
            "/api/routes/analyze/",
            {"origin": "Chicago, IL", "destination": "Denver, CO", "interval_miles": 15},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    @patch("routing.views.fetch_hourly_forecasts")
    @patch("routing.views.fetch_three_routes")
    @patch("routing.views.geocode_place")
    def test_analyze_routes_happy_path(self, mock_geo, mock_osrm, mock_wx):
        mock_geo.side_effect = [
            {"label": "Chicago, IL", "lat": 41.88, "lon": -87.63},
            {"label": "Milwaukee, WI", "lat": 43.04, "lon": -87.91},
        ]
        base_route = {
            "distance": 90 * METERS_PER_MILE,
            "duration": 5400.0,
            "geometry": {
                "type": "LineString",
                "coordinates": [[-87.63, 41.88], [-87.91, 43.04]],
            },
            "legs": [{"annotation": {"distance": [90 * METERS_PER_MILE], "duration": [5400.0]}}],
        }
        mock_osrm.return_value = [base_route, base_route, base_route]

        def fake_forecasts(points, forecast_days=7):
            return [
                {
                    "hourly": {
                        "time": [f"2026-12-15T{h:02d}:00" for h in range(24)]
                        + [f"2026-12-16T{h:02d}:00" for h in range(24)]
                        + [f"2026-12-17T{h:02d}:00" for h in range(24)],
                        "wind_speed_10m": [15.0] * 72,
                        "rain": [0.0] * 72,
                        "snowfall": [0.0] * 72,
                        "precipitation": [0.0] * 72,
                        "temperature_2m": [38.0] * 72,
                        "weather_code": [0] * 72,
                    }
                }
                for _ in points
            ]

        mock_wx.side_effect = fake_forecasts

        res = self.client.post(
            "/api/routes/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "Milwaukee, WI",
                "departure_time": "2026-12-15T12:00:00Z",
                "load_weight": 42000,
                "interval_miles": 25,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(len(body["routes"]), 3)
        self.assertEqual(body["recommended_route_id"], body["routes"][0]["id"])
        self.assertEqual(body["corridor_heatmap"]["hours"], 49)
