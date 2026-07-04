# MTF Chart And Scanner Context

This file is a handoff note for continuing the MTF support/resistance alert project from another system. It intentionally contains no secrets or access tokens.

## Repositories

- Backend: https://github.com/nooktrade/backend
- Frontend: https://github.com/nooktrade/frontend

Clone both repos side by side when continuing development:

```bash
git clone https://github.com/nooktrade/backend.git
git clone https://github.com/nooktrade/frontend.git
```

## Product Goal

Build a React + Django swing-trading scanner for MTF-eligible NSE stocks. The app computes support and resistance zones from daily, weekly, and monthly candles, renders them on TradingView Lightweight Charts, supports watchlists, and produces an end-of-day email report.

V1 is single-user, SQLite-backed, and focused on EOD swing-trade signals. It does not place orders.

## Backend Overview

The backend is Django + Django REST Framework.

Important files:

- `scanner/models.py`: Instruments, candles, zones, signals, watchlists, report runs, recipients, and job runs.
- `scanner/services/zone_engine.py`: Core ATR, pivot, clustering, scoring, and signal logic.
- `scanner/services/analysis.py`: Persists computed zones/signals for one instrument.
- `scanner/services/candles.py`: Converts DB candles into points and derives weekly/monthly candles from daily candles.
- `scanner/services/upstox.py`: Upstox MTF instrument and historical daily candle client.
- `scanner/services/reports.py`: Daily email report HTML/text rendering and sending.
- `scanner/views.py`: REST API used by the frontend chart/scanner UI.

## Chart Data Flow

Frontend chart screen calls:

- `GET /api/scanner`: ranked scanner rows.
- `GET /api/stocks/{instrument_key}/candles?timeframe=daily&limit=520`: candle series for the selected stock.
- `GET /api/stocks/{instrument_key}/zones`: support/resistance zones for the selected stock.
- `GET /api/stocks/{instrument_key}/summary`: selected stock summary, latest candle, zones, and signals.

The frontend uses TradingView Lightweight Charts, not the licensed TradingView Advanced Charts library. Candles come from our backend, and support/resistance zones are drawn as translucent overlays using the stored zone `lower` and `upper` prices.

## Support And Resistance Algorithm

Input:

- Daily candles fetched from Upstox.
- Weekly and monthly candles derived locally from daily candles.

Pivot detection:

- Daily pivots: 5 candles left/right.
- Weekly pivots: 3 candles left/right.
- Monthly pivots: 2 candles left/right.

Zone width:

```text
max(1% of latest close, 0.5 * daily ATR14)
```

Zone clustering:

- Support zones cluster swing lows.
- Resistance zones cluster swing highs.
- 52-week and all-time high/low levels are injected as important pivots.

Zone score includes:

- Timeframe weight: daily < weekly < monthly.
- Touch count.
- Recency.
- Pivot volume vs 20-day average volume.
- Bonus for 52-week and all-time alignment.

Signals:

- Near support/resistance: close is inside the zone or within `max(0.75% of price, 0.5 * ATR14)`.
- Breakout/breakdown: close clears the zone by `0.25 * ATR14`, previous close was not already beyond the zone, and volume is at least `1.2x` the 20-day average.
- 52-week/all-time high/low signals are generated when close is within 0.5% of the relevant level.

## Setup From Another System

Backend:

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo_data
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Frontend:

```bash
cd frontend
pnpm install
pnpm dev --host 127.0.0.1
```

Open:

```text
http://127.0.0.1:5173
```

## Real Upstox Data

Create `backend/.env` from `backend/.env.example` and add a rotated Upstox token:

```text
UPSTOX_ACCESS_TOKEN=...
```

Do not commit `.env` or tokens.

Then run:

```bash
.venv/bin/python manage.py sync_instruments
.venv/bin/python manage.py sync_candles --years 3
.venv/bin/python manage.py compute_zones
```

For EOD reports:

```bash
.venv/bin/python manage.py run_eod_scheduler
```

The scheduler waits for about 16:05 IST on weekdays and calls the report builder. If no fresh daily candle exists for the current date, the report is skipped and logged.

## Demo Data

`seed_demo_data` creates deterministic demo instruments and 420 recent business-day daily candles. It then derives weekly/monthly candles and computes zones/signals.

Demo symbols:

- RELIANCE
- TCS
- HDFCBANK
- INFY
- ICICIBANK
- SBIN

## API Notes

Main endpoints:

- `/api/meta`
- `/api/instruments`
- `/api/watchlists/`
- `/api/scanner`
- `/api/stocks/{instrument_key}/summary`
- `/api/stocks/{instrument_key}/candles`
- `/api/stocks/{instrument_key}/zones`
- `/api/reports/latest`
- `/api/reports/{id}`
- `/api/settings/recipients`

Scanner filters supported by query params:

- `signal`
- `timeframe`
- `watchlist`
- `search`
- `min_score`
- `limit`

## Frontend Chart Notes

The frontend chart component is in `frontend/src/components/ChartPanel.tsx`.

Current UI theme:

- Blue primary/support/up-candle accent.
- Red resistance/down-candle accent.
- Dark and light themes are both supported.
- Light theme contrast was fixed by making `.app` own `color: var(--text)`.

The chart overlays are not TradingView drawings. They are DOM bands positioned from `series.priceToCoordinate(Number(zone.upper/lower))`.

## Tests

Backend:

```bash
.venv/bin/python manage.py test
```

Frontend:

```bash
pnpm test
pnpm build
```

Current known passing state before this handoff:

- Backend tests: 10 passed.
- Frontend tests: 2 passed.
- Frontend production build: passed.
- Browser smoke checked: scanner rows, chart canvases, and zone overlays render with no app console errors.

## Security Notes

- A raw Upstox token was shared during the original build conversation. Rotate it before using real data.
- Only store the new token in `.env`.
- `.env`, SQLite DB files, logs, build output, and dependency folders are ignored by Git.

