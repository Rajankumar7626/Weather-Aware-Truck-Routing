import { useEffect, useState } from 'react';
import { Loader2, Navigation, Truck, AlertCircle, Info } from 'lucide-react';
import { analyzeRoutes } from './api';
import { ForecastSlider } from './components/ForecastSlider';
import { LocationInput } from './components/LocationInput';
import { RouteMap } from './components/RouteMap';
import { RouteSummaryCard } from './components/RouteSummaryCard';
import type { AnalysisResponse, HeatmapMetric } from './types';

function defaultDepartureLocal(): string {
  const now = new Date();
  now.setMinutes(Math.ceil(now.getMinutes() / 15) * 15, 0, 0);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(
    now.getHours()
  )}:${pad(now.getMinutes())}`;
}

const SAMPLE_CORRIDORS = [
  { label: 'Chicago → Denver', origin: 'Chicago, IL', destination: 'Denver, CO', weight: 42000 },
  { label: 'Seattle → Salt Lake', origin: 'Seattle, WA', destination: 'Salt Lake City, UT', weight: 36000 },
  { label: 'Dallas → Atlanta', origin: 'Dallas, TX', destination: 'Atlanta, GA', weight: 28000 },
];

export function App() {
  const [origin, setOrigin] = useState('Chicago, IL');
  const [destination, setDestination] = useState('Denver, CO');
  const [departureLocal, setDepartureLocal] = useState(defaultDepartureLocal);
  const [loadWeight, setLoadWeight] = useState('42000');
  const [intervalMiles, setIntervalMiles] = useState<10 | 25 | 50>(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);

  const [hourOffset, setHourOffset] = useState(0);
  const [heatmapMetric, setHeatmapMetric] = useState<HeatmapMetric>('risk');
  const [isPlaying, setIsPlaying] = useState(false);
  const [focusPoint, setFocusPoint] = useState<{ lat: number; lon: number; ts: number } | null>(null);
  const [showRules, setShowRules] = useState(false);

  useEffect(() => {
    if (!isPlaying) return;
    const maxHour = Math.max(0, (analysis?.corridor_heatmap?.hours || 49) - 1);
    const id = window.setInterval(() => {
      setHourOffset((prev) => (prev >= maxHour ? 0 : prev + 1));
    }, 320);
    return () => window.clearInterval(id);
  }, [isPlaying, analysis]);

  async function runAnalysis(e?: React.FormEvent) {
    if (e) e.preventDefault();
    setError(null);
    setLoading(true);
    setIsPlaying(false);
    setHourOffset(0);

    try {
      const isoDeparture = new Date(departureLocal).toISOString();
      const result = await analyzeRoutes({
        origin,
        destination,
        departure_time: isoDeparture,
        load_weight: Number(loadWeight) || 0,
        interval_miles: intervalMiles,
      });
      setAnalysis(result);
      setSelectedRouteId(result.recommended_route_id || result.routes[0]?.id || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to analyze routes.');
    } finally {
      setLoading(false);
    }
  }

  function applySample(sample: (typeof SAMPLE_CORRIDORS)[number]) {
    setOrigin(sample.origin);
    setDestination(sample.destination);
    setLoadWeight(String(sample.weight));
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <header className="brand-header">
          <div className="brand-title-row">
            <div className="brand-logo" aria-hidden="true">
              <Truck size={20} />
            </div>
            <div>
              <h1>Spotter RouteSafe</h1>
              <p>Weather-Aware Truck Routing</p>
            </div>
          </div>
          <button
            type="button"
            className="rules-toggle-btn"
            aria-expanded={showRules}
            onClick={() => setShowRules((v) => !v)}
          >
            <Info size={14} aria-hidden="true" />
            <span>Risk Rules</span>
          </button>
        </header>

        {showRules && (
          <div className="rules-drawer" role="region" aria-label="Weather and load risk rules">
            <div className="rules-grid">
              <span><strong>Wind:</strong> &lt;25 Low, 25–34 Mod, 35–44 High, 45–54 Severe, ≥55 No Travel</span>
              <span><strong>Rain:</strong> &lt;0.10 Low, 0.10–0.25 Mod, 0.25–0.50 High, 0.50–1.00 Severe, &gt;1.00 No Travel</span>
              <span><strong>Snow:</strong> &lt;0.5 Low, 0.5–1.0 Mod, 1.0–2.0 High, 2.0–3.0 Severe, &gt;3.0 No Travel</span>
              <span><strong>Load:</strong> 45–54 mph + &gt;30k lb → No Travel; 35–44 mph + &gt;40k lb → Severe</span>
            </div>
          </div>
        )}

        <form className="trip-form" onSubmit={runAnalysis}>
          <div className="sample-pills" aria-label="Quick sample routes">
            {SAMPLE_CORRIDORS.map((s) => (
              <button
                key={s.label}
                type="button"
                className="sample-pill"
                onClick={() => applySample(s)}
              >
                {s.label}
              </button>
            ))}
          </div>

          <LocationInput
            id="origin-input"
            name="origin"
            label="Origin"
            value={origin}
            placeholder="e.g. Chicago, IL"
            onChange={setOrigin}
          />

          <LocationInput
            id="destination-input"
            name="destination"
            label="Destination"
            value={destination}
            placeholder="e.g. Denver, CO"
            onChange={setDestination}
          />

          <div className="form-row-2">
            <div className="field">
              <label htmlFor="departure-input">
                Departure <span aria-hidden="true" className="req-star">*</span>
              </label>
              <input
                id="departure-input"
                name="departure_time"
                type="datetime-local"
                value={departureLocal}
                required
                onChange={(e) => setDepartureLocal(e.target.value)}
              />
            </div>

            <div className="field">
              <label htmlFor="load-weight-input">
                Load Weight (lb) <span aria-hidden="true" className="req-star">*</span>
              </label>
              <input
                id="load-weight-input"
                name="load_weight"
                type="number"
                min={0}
                max={200000}
                step={500}
                value={loadWeight}
                required
                onChange={(e) => setLoadWeight(e.target.value)}
              />
            </div>
          </div>

          <fieldset className="interval-fieldset">
            <legend>Weather Sampling Interval</legend>
            <div className="interval-options">
              {([10, 25, 50] as const).map((miles) => (
                <label key={miles} className="interval-radio">
                  <input
                    type="radio"
                    name="interval_miles"
                    value={miles}
                    checked={intervalMiles === miles}
                    onChange={() => setIntervalMiles(miles)}
                  />
                  <span>Every {miles} mi</span>
                </label>
              ))}
            </div>
          </fieldset>

          <button type="submit" className="submit-btn" disabled={loading}>
            {loading ? (
              <>
                <Loader2 size={17} className="spin" aria-hidden="true" />
                <span>Analyzing 3 Routes &amp; Weather…</span>
              </>
            ) : (
              <>
                <Navigation size={17} aria-hidden="true" />
                <span>Find Safest Route</span>
              </>
            )}
          </button>
        </form>

        {error && (
          <div className="error-banner" role="alert">
            <AlertCircle size={16} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <section className="results-section" aria-live="polite">
          {!analysis && !loading && (
            <div className="empty-state">
              Enter your origin, destination, departure time, and load weight to evaluate 3 route
              options against hourly weather forecasts.
            </div>
          )}

          {analysis && (
            <div className="routes-list">
              <div className="results-meta">
                <span>{analysis.routes.length} routes evaluated</span>
                <span>&middot;</span>
                <span>{analysis.load_weight.toLocaleString()} lb load</span>
                <span>&middot;</span>
                <span>{analysis.interval_miles} mi interval</span>
              </div>
              {analysis.routes.map((route) => (
                <RouteSummaryCard
                  key={route.id}
                  route={route}
                  selected={route.id === selectedRouteId}
                  onSelect={() => setSelectedRouteId(route.id)}
                  onFocusCheckpoint={(lat, lon) => setFocusPoint({ lat, lon, ts: Date.now() })}
                />
              ))}
            </div>
          )}
        </section>
      </aside>

      <main className="map-stage">
        <RouteMap
          analysis={analysis}
          selectedRouteId={selectedRouteId}
          onSelectRoute={setSelectedRouteId}
          hourOffset={hourOffset}
          heatmapMetric={heatmapMetric}
          focusPoint={focusPoint}
        />

        <div className="map-legend" aria-label="Risk level legend">
          <span className="legend-item"><i style={{ background: '#22c55e' }} /> Low</span>
          <span className="legend-item"><i style={{ background: '#eab308' }} /> Moderate</span>
          <span className="legend-item"><i style={{ background: '#f97316' }} /> High</span>
          <span className="legend-item"><i style={{ background: '#ef4444' }} /> Severe</span>
          <span className="legend-item"><i style={{ background: '#c026d3' }} /> No Travel</span>
        </div>

        {analysis?.corridor_heatmap && (
          <ForecastSlider
            heatmap={analysis.corridor_heatmap}
            hourOffset={hourOffset}
            onHourChange={(h) => {
              setIsPlaying(false);
              setHourOffset(h);
            }}
            metric={heatmapMetric}
            onMetricChange={setHeatmapMetric}
            isPlaying={isPlaying}
            onTogglePlay={() => setIsPlaying((p) => !p)}
          />
        )}
      </main>
    </div>
  );
}

export default App;
