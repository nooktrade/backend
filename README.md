# MTF Zone Terminal Backend

Django + Django REST Framework backend for the MTF support/resistance scanner.

## Setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo_data
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

## Real Data Jobs

Put a rotated Upstox token in `.env`, then run:

```bash
.venv/bin/python manage.py sync_instruments
.venv/bin/python manage.py sync_candles --years 3
.venv/bin/python manage.py compute_zones
.venv/bin/python manage.py run_eod_scheduler
```

## Checks

```bash
.venv/bin/python manage.py test
```

