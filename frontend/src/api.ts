import type { AnalysisResponse, AnalyzeRequest, PlaceSuggestion } from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '';

export async function fetchSuggestions(query: string, signal?: AbortSignal): Promise<PlaceSuggestion[]> {
  if (query.trim().length < 2) return [];
  const res = await fetch(`${API_BASE}/api/geocode/suggest/?q=${encodeURIComponent(query)}`, { signal });
  if (!res.ok) return [];
  const data = await res.json();
  return data.results || [];
}

export async function analyzeRoutes(payload: AnalyzeRequest): Promise<AnalysisResponse> {
  const res = await fetch(`${API_BASE}/api/routes/analyze/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed with status ${res.status}`);
  }
  return data as AnalysisResponse;
}
