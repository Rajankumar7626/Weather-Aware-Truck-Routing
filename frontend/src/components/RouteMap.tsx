import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { AnalysisResponse, HeatmapMetric, RiskLevel } from '../types';

maplibregl.setWorkerUrl(workerUrl);

interface RouteMapProps {
  analysis: AnalysisResponse | null;
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
  hourOffset: number;
  heatmapMetric: HeatmapMetric;
  focusPoint: { lat: number; lon: number; ts: number } | null;
}

const RISK_COLORS: Record<RiskLevel, string> = {
  Low: '#22c55e',
  Moderate: '#eab308',
  High: '#f97316',
  Severe: '#ef4444',
  'No Travel': '#c026d3',
};

const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json';

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function normalizeWeight(
  point: { risk: number[]; wind: number[]; rain: number[]; snow: number[] },
  hour: number,
  metric: HeatmapMetric
): number {
  const idx = Math.min(Math.max(0, hour), point.risk.length - 1);
  if (metric === 'wind') {
    return Math.min(1, (point.wind[idx] || 0) / 60);
  }
  if (metric === 'rain') {
    return Math.min(1, (point.rain[idx] || 0) / 1.0);
  }
  if (metric === 'snow') {
    return Math.min(1, (point.snow[idx] || 0) / 3.0);
  }
  // Risk score 1..5 -> 0.15..1.0
  const score = point.risk[idx] || 1;
  return (score - 1) / 4 * 0.85 + 0.15;
}

export function RouteMap({
  analysis,
  selectedRouteId,
  onSelectRoute,
  hourOffset,
  heatmapMetric,
  focusPoint,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapLoaded, setMapLoaded] = useState(false);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;

  // Initialize MapLibre once
  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAP_STYLE,
      center: [-96.5, 39.5],
      zoom: 4,
      attributionControl: false,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');

    const popup = new maplibregl.Popup({
      closeButton: true,
      closeOnClick: false,
      maxWidth: '280px',
      className: 'wx-popup',
    });
    popupRef.current = popup;

    map.on('load', () => {
      setMapLoaded(true);

      map.addSource('corridor-heatmap-src', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });

      map.addLayer({
        id: 'corridor-heatmap',
        type: 'heatmap',
        source: 'corridor-heatmap-src',
        paint: {
          'heatmap-weight': ['get', 'weight'],
          'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 3, 1.1, 8, 1.6],
          'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 3, 28, 6, 44, 9, 64],
          'heatmap-opacity': 0.72,
          'heatmap-color': [
            'interpolate',
            ['linear'],
            ['heatmap-density'],
            0, 'rgba(0,0,0,0)',
            0.15, 'rgba(34, 197, 94, 0.35)',
            0.35, 'rgba(234, 179, 8, 0.55)',
            0.6, 'rgba(249, 115, 22, 0.75)',
            0.82, 'rgba(239, 68, 68, 0.88)',
            1, 'rgba(217, 70, 239, 0.95)',
          ],
        },
      });

      map.addSource('routes-src', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });

      map.addLayer({
        id: 'routes-casing',
        type: 'line',
        source: 'routes-src',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': '#090d16',
          'line-width': ['case', ['get', 'isSelected'], 8, 5],
          'line-opacity': ['case', ['get', 'isSelected'], 0.85, 0.45],
        },
      });

      map.addLayer({
        id: 'routes-line',
        type: 'line',
        source: 'routes-src',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': [
            'case',
            ['get', 'isSelected'],
            ['case', ['get', 'isRecommended'], '#10b981', '#38bdf8'],
            ['case', ['get', 'isRecommended'], '#059669', '#64748b'],
          ],
          'line-width': ['case', ['get', 'isSelected'], 4.5, 3],
          'line-opacity': ['case', ['get', 'isSelected'], 0.98, 0.6],
        },
      });

      map.addSource('checkpoints-src', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });

      map.addLayer({
        id: 'checkpoints-layer',
        type: 'circle',
        source: 'checkpoints-src',
        paint: {
          'circle-radius': ['case', ['get', 'isSelectedRoute'], 6.5, 4],
          'circle-color': ['get', 'color'],
          'circle-stroke-color': '#0f172a',
          'circle-stroke-width': ['case', ['get', 'isSelectedRoute'], 2, 1],
          'circle-opacity': ['case', ['get', 'isSelectedRoute'], 0.95, 0.45],
        },
      });

      map.on('click', 'routes-line', (e: maplibregl.MapLayerMouseEvent) => {
        const feat = e.features?.[0];
        const routeId = feat?.properties?.routeId;
        if (routeId) onSelectRouteRef.current(routeId);
      });

      map.on('mouseenter', 'routes-line', () => {
        map.getCanvas().style.cursor = 'pointer';
      });
      map.on('mouseleave', 'routes-line', () => {
        map.getCanvas().style.cursor = '';
      });

      map.on('click', 'checkpoints-layer', (e: maplibregl.MapLayerMouseEvent) => {
        const feat = e.features?.[0];
        if (!feat || feat.geometry.type !== 'Point') return;
        const p = feat.properties || {};
        const coords = feat.geometry.coordinates as [number, number];
        const etaStr = p.etaIso
          ? new Date(p.etaIso).toLocaleString(undefined, {
              month: 'short',
              day: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
            })
          : '';
        const reasons: string[] = p.reasonsJson ? JSON.parse(p.reasonsJson) : [];
        const html = `
          <div class="wx-popup-body">
            <div class="wx-popup-head">
              <strong>${escapeHtml(String(p.routeName || ''))} &middot; Mi ${escapeHtml(String(p.mileMarker ?? 0))}</strong>
              <span class="wx-badge" style="background:${escapeHtml(String(p.color || '#22c55e'))}">${escapeHtml(String(p.riskLevel || 'Low'))}</span>
            </div>
            <div class="wx-popup-eta">ETA: ${escapeHtml(etaStr)}</div>
            <div class="wx-popup-grid">
              <span>Wind: <b>${escapeHtml(String(p.windMph ?? 0))} mph</b></span>
              <span>Temp: <b>${escapeHtml(String(p.tempF ?? 0))} °F</b></span>
              <span>Rain: <b>${escapeHtml(String(p.rainIn ?? 0))} in/hr</b></span>
              <span>Snow: <b>${escapeHtml(String(p.snowIn ?? 0))} in/hr</b></span>
            </div>
            ${reasons.length ? `<div class="wx-popup-reasons">${reasons.map(escapeHtml).join('<br/>')}</div>` : ''}
          </div>
        `;
        popup.setLngLat(coords).setHTML(html).addTo(map);
      });

      map.on('mouseenter', 'checkpoints-layer', () => {
        map.getCanvas().style.cursor = 'pointer';
      });
      map.on('mouseleave', 'checkpoints-layer', () => {
        map.getCanvas().style.cursor = '';
      });
    });

    mapRef.current = map;
    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      popup.remove();
      map.remove();
      mapRef.current = null;
      setMapLoaded(false);
    };
  }, []);

  // Update routes, checkpoints, and origin/destination pins
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapLoaded) return;

    const routesSrc = map.getSource('routes-src') as maplibregl.GeoJSONSource | undefined;
    const cpSrc = map.getSource('checkpoints-src') as maplibregl.GeoJSONSource | undefined;
    if (!routesSrc || !cpSrc) return;

    if (!analysis) {
      routesSrc.setData({ type: 'FeatureCollection', features: [] });
      cpSrc.setData({ type: 'FeatureCollection', features: [] });
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      return;
    }

    // Put selected route last so it draws on top
    const orderedRoutes = [...analysis.routes].sort((a, b) =>
      a.id === selectedRouteId ? 1 : b.id === selectedRouteId ? -1 : 0
    );

    routesSrc.setData({
      type: 'FeatureCollection',
      features: orderedRoutes.map((r) => ({
        type: 'Feature',
        properties: {
          routeId: r.id,
          isSelected: r.id === selectedRouteId,
          isRecommended: r.is_recommended,
        },
        geometry: r.geometry,
      })),
    });

    const cpFeatures = orderedRoutes.flatMap((r) =>
      r.checkpoints.map((cp) => ({
        type: 'Feature' as const,
        properties: {
          routeId: r.id,
          routeName: r.name,
          isSelectedRoute: r.id === selectedRouteId,
          mileMarker: cp.mile_marker,
          etaIso: cp.eta_iso,
          riskLevel: cp.risk.level,
          color: RISK_COLORS[cp.risk.level],
          windMph: cp.weather.wind_mph,
          rainIn: cp.weather.rain_in_hr,
          snowIn: cp.weather.snow_in_hr,
          tempF: cp.weather.temp_f,
          reasonsJson: JSON.stringify(cp.risk.reasons),
        },
        geometry: {
          type: 'Point' as const,
          coordinates: [cp.lon, cp.lat],
        },
      }))
    );

    cpSrc.setData({ type: 'FeatureCollection', features: cpFeatures });
  }, [analysis, selectedRouteId, mapLoaded]);

  // Fit map bounds & place A/B pins whenever a new analysis arrives
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapLoaded || !analysis) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const makePin = (label: string, color: string) => {
      const el = document.createElement('div');
      el.className = 'endpoint-pin';
      el.style.background = color;
      el.textContent = label;
      return el;
    };

    const originMarker = new maplibregl.Marker({ element: makePin('A', '#10b981') })
      .setLngLat([analysis.origin.lon, analysis.origin.lat])
      .addTo(map);
    const destMarker = new maplibregl.Marker({ element: makePin('B', '#ef4444') })
      .setLngLat([analysis.destination.lon, analysis.destination.lat])
      .addTo(map);
    markersRef.current = [originMarker, destMarker];

    const bounds = new maplibregl.LngLatBounds();
    analysis.routes.forEach((r) => {
      r.geometry.coordinates.forEach(([lon, lat]) => bounds.extend([lon, lat]));
    });
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: { top: 60, bottom: 130, left: 60, right: 60 }, duration: 700 });
    }
  }, [analysis, mapLoaded]);

  // Update 0-48h corridor heatmap smoothly via requestAnimationFrame
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapLoaded) return;

    const rafId = window.requestAnimationFrame(() => {
      const hmSrc = map.getSource('corridor-heatmap-src') as maplibregl.GeoJSONSource | undefined;
      if (!hmSrc) return;
      if (!analysis?.corridor_heatmap?.points?.length) {
        hmSrc.setData({ type: 'FeatureCollection', features: [] });
        return;
      }

      hmSrc.setData({
        type: 'FeatureCollection',
        features: analysis.corridor_heatmap.points.map((pt) => ({
          type: 'Feature',
          properties: {
            weight: normalizeWeight(pt, hourOffset, heatmapMetric),
          },
          geometry: {
            type: 'Point',
            coordinates: [pt.lon, pt.lat],
          },
        })),
      });
    });

    return () => window.cancelAnimationFrame(rafId);
  }, [analysis, hourOffset, heatmapMetric, mapLoaded]);

  // Fly to focused checkpoint
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusPoint) return;
    map.flyTo({ center: [focusPoint.lon, focusPoint.lat], zoom: 8.5, essential: true });
  }, [focusPoint]);

  return <div ref={containerRef} className="map-canvas" aria-label="Interactive truck routing and weather map" />;
}
