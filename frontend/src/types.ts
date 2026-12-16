export type RiskLevel = 'Low' | 'Moderate' | 'High' | 'Severe' | 'No Travel';

export type HeatmapMetric = 'risk' | 'wind' | 'rain' | 'snow';

export interface PlaceSuggestion {
  label: string;
  lat: number;
  lon: number;
}

export interface CheckpointWeather {
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  precip_in_hr: number;
  temp_f: number;
  weather_code: number;
}

export interface CheckpointRisk {
  level: RiskLevel;
  score: number;
  wind_risk: RiskLevel;
  rain_risk: RiskLevel;
  snow_risk: RiskLevel;
  load_adjusted: boolean;
  reasons: string[];
}

export interface Checkpoint {
  index: number;
  mile_marker: number;
  segment_miles: number;
  lat: number;
  lon: number;
  elapsed_seconds: number;
  eta_iso: string;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RouteSummary {
  low_miles: number;
  moderate_miles: number;
  high_miles: number;
  severe_miles: number;
  no_travel_miles: number;
  avg_risk_score: number;
  max_risk_level: RiskLevel;
  has_no_travel: boolean;
  duration_seconds: number;
}

export interface RouteOption {
  id: string;
  name: string;
  rank: number;
  is_recommended: boolean;
  recommendation_reason: string;
  distance_miles: number;
  duration_seconds: number;
  duration_text: string;
  eta_iso: string;
  geometry: {
    type: 'LineString';
    coordinates: [number, number][];
  };
  checkpoints: Checkpoint[];
  summary: RouteSummary;
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  risk: number[];
  wind: number[];
  rain: number[];
  snow: number[];
}

export interface CorridorHeatmap {
  hours: number;
  hour_labels: string[];
  points: HeatmapPoint[];
}

export interface AnalysisResponse {
  origin: PlaceSuggestion;
  destination: PlaceSuggestion;
  departure_time: string;
  load_weight: number;
  interval_miles: 10 | 25 | 50;
  routes: RouteOption[];
  recommended_route_id: string | null;
  corridor_heatmap: CorridorHeatmap;
}

export interface AnalyzeRequest {
  origin: string;
  destination: string;
  departure_time: string;
  load_weight: number;
  interval_miles: 10 | 25 | 50;
}
