import { useEffect, useId, useRef } from 'react';
import { Pause, Play, CloudRain, Wind, Snowflake, ShieldAlert } from 'lucide-react';
import type { CorridorHeatmap, HeatmapMetric } from '../types';

interface ForecastSliderProps {
  heatmap: CorridorHeatmap;
  hourOffset: number;
  onHourChange: (hour: number) => void;
  metric: HeatmapMetric;
  onMetricChange: (metric: HeatmapMetric) => void;
  isPlaying: boolean;
  onTogglePlay: () => void;
}

const METRICS: { id: HeatmapMetric; label: string; icon: typeof ShieldAlert }[] = [
  { id: 'risk', label: 'Risk', icon: ShieldAlert },
  { id: 'wind', label: 'Wind', icon: Wind },
  { id: 'rain', label: 'Rain', icon: CloudRain },
  { id: 'snow', label: 'Snow', icon: Snowflake },
];

export function ForecastSlider({
  heatmap,
  hourOffset,
  onHourChange,
  metric,
  onMetricChange,
  isPlaying,
  onTogglePlay,
}: ForecastSliderProps) {
  const sliderId = useId();
  const sliderRef = useRef<HTMLInputElement>(null);
  const maxHour = Math.max(0, (heatmap.hours || 49) - 1);

  useEffect(() => {
    const el = sliderRef.current;
    if (!el) return;
    el.style.setProperty('--attr-min', '0');
    el.style.setProperty('--attr-max', String(maxHour));
    el.style.setProperty('--control-value', String(hourOffset));
  }, [hourOffset, maxHour]);

  const rawIso = heatmap.hour_labels?.[hourOffset];
  const formattedTime = rawIso
    ? new Date(rawIso).toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : `+${hourOffset}h`;

  return (
    <section className="forecast-overlay" aria-label="0 to 48 hour weather heatmap forecast">
      <div className="forecast-header">
        <div className="forecast-time-group">
          <button
            type="button"
            className="play-btn"
            onClick={onTogglePlay}
            aria-label={isPlaying ? 'Pause forecast animation' : 'Play forecast animation'}
          >
            {isPlaying ? <Pause size={15} /> : <Play size={15} />}
          </button>
          <div>
            <div className="forecast-title">Corridor Weather Heatmap</div>
            <div className="forecast-subtitle">
              +{hourOffset}h forecast &middot; {formattedTime}
            </div>
          </div>
        </div>

        <div className="metric-pills" role="group" aria-label="Heatmap layer metric">
          {METRICS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              className={metric === id ? 'metric-pill active' : 'metric-pill'}
              aria-pressed={metric === id}
              onClick={() => onMetricChange(id)}
            >
              <Icon size={13} aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="slider-row">
        <label htmlFor={sliderId} className="visually-hidden">
          Forecast hour offset (0 to {maxHour} hours)
        </label>
        <span className="slider-bound" aria-hidden="true">0h</span>
        <input
          ref={sliderRef}
          id={sliderId}
          type="range"
          min={0}
          max={maxHour}
          step={1}
          value={hourOffset}
          aria-valuetext={`+${hourOffset} hours (${formattedTime})`}
          onChange={(e) => onHourChange(Number(e.target.value))}
          className="forecast-range"
        />
        <span className="slider-bound" aria-hidden="true">{maxHour}h</span>
      </div>
    </section>
  );
}
