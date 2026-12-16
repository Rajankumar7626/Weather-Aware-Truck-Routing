import { useState } from 'react';
import { Award, ChevronDown, ChevronUp, Clock, AlertTriangle, Route } from 'lucide-react';
import type { RiskLevel, RouteOption } from '../types';

interface RouteSummaryCardProps {
  route: RouteOption;
  selected: boolean;
  onSelect: () => void;
  onFocusCheckpoint: (lat: number, lon: number) => void;
}

const RISK_CLASS: Record<RiskLevel, string> = {
  Low: 'risk-low',
  Moderate: 'risk-moderate',
  High: 'risk-high',
  Severe: 'risk-severe',
  'No Travel': 'risk-no-travel',
};

export function RouteSummaryCard({
  route,
  selected,
  onSelect,
  onFocusCheckpoint,
}: RouteSummaryCardProps) {
  const [expanded, setExpanded] = useState(false);
  const { summary } = route;

  const etaFormatted = new Date(route.eta_iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <article
      className={`route-card ${selected ? 'selected' : ''} ${
        route.is_recommended ? 'recommended' : ''
      }`}
    >
      <button
        type="button"
        className="route-card-header"
        onClick={onSelect}
        aria-pressed={selected}
      >
        <div className="route-title-row">
          <div className="route-name-group">
            <Route size={16} aria-hidden="true" />
            <span className="route-name">{route.name}</span>
            {route.is_recommended ? (
              <span className="badge badge-recommended">
                <Award size={12} aria-hidden="true" /> Recommended
              </span>
            ) : (
              <span className="badge badge-alt">Option #{route.rank}</span>
            )}
          </div>
          <span className={`risk-pill ${RISK_CLASS[summary.max_risk_level]}`}>
            Max: {summary.max_risk_level}
          </span>
        </div>

        <div className="route-metrics-row">
          <span>{route.distance_miles.toLocaleString()} mi</span>
          <span>&middot;</span>
          <span className="inline-icon">
            <Clock size={13} aria-hidden="true" /> {route.duration_text}
          </span>
          <span>&middot;</span>
          <span>ETA {etaFormatted}</span>
        </div>

        <div className="risk-miles-grid">
          <div className="risk-mile-chip risk-low">
            <strong>{summary.low_miles}</strong>
            <span>Low mi</span>
          </div>
          <div className="risk-mile-chip risk-moderate">
            <strong>{summary.moderate_miles}</strong>
            <span>Mod mi</span>
          </div>
          <div className="risk-mile-chip risk-high">
            <strong>{summary.high_miles}</strong>
            <span>High mi</span>
          </div>
          <div className="risk-mile-chip risk-severe">
            <strong>{summary.severe_miles}</strong>
            <span>Severe mi</span>
          </div>
          <div className="risk-mile-chip risk-no-travel">
            <strong>{summary.no_travel_miles}</strong>
            <span>No Travel</span>
          </div>
        </div>

        <div className="route-reason">
          {summary.has_no_travel && (
            <AlertTriangle size={14} className="warn-icon" aria-hidden="true" />
          )}
          <span>{route.recommendation_reason}</span>
        </div>
      </button>

      <div className="route-card-footer">
        <button
          type="button"
          className="expand-btn"
          aria-expanded={expanded}
          onClick={() => setExpanded((v) => !v)}
        >
          <span>{expanded ? 'Hide' : 'Show'} {route.checkpoints.length} checkpoints</span>
          {expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>
      </div>

      {expanded && (
        <div className="checkpoint-list">
          {route.checkpoints.map((cp) => (
            <button
              key={cp.index}
              type="button"
              className="checkpoint-row"
              onClick={() => onFocusCheckpoint(cp.lat, cp.lon)}
            >
              <div className="cp-left">
                <span className="cp-mile">Mi {cp.mile_marker}</span>
                <span className="cp-eta">
                  {new Date(cp.eta_iso).toLocaleTimeString(undefined, {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </span>
              </div>
              <div className="cp-wx">
                {cp.weather.wind_mph} mph &middot; {cp.weather.rain_in_hr}&quot; rain &middot;{' '}
                {cp.weather.snow_in_hr}&quot; snow
              </div>
              <span className={`risk-pill small ${RISK_CLASS[cp.risk.level]}`}>
                {cp.risk.level}
              </span>
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
