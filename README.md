# Spotter — Weather-Aware Truck Routing

A full-stack **React + Django** web application that helps truck drivers choose the safest route based on hourly weather forecasts, load weight, and travel time.

## Live Deployment

- **Frontend (Vercel):** https://weather-aware-truck-routing-wldl.vercel.app
- **Backend API (Render):** https://weather-aware-truck-routing-y28i.onrender.com/api/health/

## Features

- **3 Route Options**: Queries OSRM for up to 3 distinct driving routes (with lateral via-point fallback if fewer than 3 alternatives exist).
- **ETA-Matched Weather Sampling**: Samples Open-Meteo hourly forecasts (`wind_speed_10m`, `rain`, `snowfall`, `temperature_2m`) every **10 / 25 / 50 miles** using each checkpoint's exact estimated arrival time.
- **Weather & Load-Weight Risk Engine**:
  - **Wind**: `<25` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `≥55 mph` No Travel
  - **Rain**: `<0.10` Low, `0.10–0.25` Moderate, `0.25–0.50` High, `0.50–1.00` Severe, `>1.00 in/hr` No Travel
  - **Snow**: `<0.5` Low, `0.5–1.0` Moderate, `1.0–2.0` High, `2.0–3.0` Severe, `>3.0 in/hr` No Travel
  - **Load Rules**: `≥55 mph` → No Travel (any load); `45–54 mph` + `>30,000 lb` → No Travel; `35–44 mph` + `>40,000 lb` → Severe
- **Route Recommendation**: Ranks routes by fewest No Travel miles → fewest Severe miles → fewest High miles → lowest average risk → shortest travel time.
- **Interactive Map & 0–48h Corridor Heatmap**: Powered by MapLibre GL JS with risk-colored checkpoints, clickable popups, route comparison cards, and a 60fps 0–48 hour forecast slider with Risk / Wind / Rain / Snow layers and playback.

## Tech Stack

- **Backend**: Django, Django REST Framework, `requests`, `whitenoise`, `gunicorn`
- **Frontend**: React, TypeScript, Vite, MapLibre GL JS, Lucide Icons
- **External APIs (Zero-Key)**: OSRM (routing), Open-Meteo (hourly weather), Photon & Nominatim (geocoding)

## Local Development

### 1. Backend (Django)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

The API runs at `http://127.0.0.1:8000/api/`.

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173` (with `/api` proxied to `127.0.0.1:8000`).

### 3. Running Tests

```bash
cd backend
python manage.py test routing
```

```bash
cd frontend
npm run build
```

## API Endpoints

- `GET /api/health/` — Health check
- `GET /api/geocode/suggest/?q=<query>` — Autocomplete place suggestions (Photon / Nominatim)
- `POST /api/routes/analyze/` — Evaluates 3 routes, ETA-matched checkpoints, risk scores, recommendation ranking, and the 0–48h corridor heatmap

## Deployment (Vercel + Render)

- **Frontend (`frontend/`)** is deployed on **Vercel** with `VITE_API_BASE_URL` pointing to the Render backend.
- **Backend (`backend/`)** is deployed on **Render** with Gunicorn + WhiteNoise (or as a single service via [render.yaml](render.yaml)).
