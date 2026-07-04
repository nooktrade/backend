from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from scanner.models import Candle, Instrument, Signal, Zone
from scanner.services.candles import points_for_instrument, sync_derived_timeframes
from scanner.services.zone_engine import build_signals, build_zones


def decimalize(value: float) -> Decimal:
    return Decimal(str(round(value, 4)))


@transaction.atomic
def compute_and_store_for_instrument(instrument: Instrument) -> dict[str, int]:
    sync_derived_timeframes(instrument)
    daily = points_for_instrument(instrument, Candle.DAILY)
    weekly = points_for_instrument(instrument, Candle.WEEKLY)
    monthly = points_for_instrument(instrument, Candle.MONTHLY)

    zone_candidates = build_zones(daily, weekly, monthly)
    Zone.objects.filter(instrument=instrument).delete()
    stored_zones: list[tuple[Zone, object]] = []
    for candidate in zone_candidates:
        zone = Zone.objects.create(
            instrument=instrument,
            kind=candidate.kind,
            timeframe=candidate.timeframe,
            lower=decimalize(candidate.lower),
            upper=decimalize(candidate.upper),
            center=decimalize(candidate.center),
            strength_score=candidate.strength_score,
            touch_count=candidate.touch_count,
            first_touch_date=candidate.first_touch_date,
            last_touch_date=candidate.last_touch_date,
            source_timeframes=candidate.source_timeframes,
            is_52_week=candidate.is_52_week,
            is_all_time=candidate.is_all_time,
            latest_close_at_calc=decimalize(candidate.latest_close_at_calc) if candidate.latest_close_at_calc is not None else None,
            distance_pct=candidate.distance_pct,
            metadata=candidate.metadata,
        )
        stored_zones.append((zone, candidate))

    if not daily:
        return {"zones": 0, "signals": 0}

    latest_date = daily[-1].trade_date
    Signal.objects.filter(instrument=instrument, trade_date=latest_date).delete()
    zone_by_identity = {id(candidate): zone for zone, candidate in stored_zones}
    signal_candidates = build_signals(daily, zone_candidates)
    for candidate in signal_candidates:
        Signal.objects.create(
            instrument=instrument,
            zone=zone_by_identity.get(id(candidate.zone)) if candidate.zone else None,
            signal_type=candidate.signal_type,
            trade_date=candidate.trade_date,
            price=decimalize(candidate.price),
            score=candidate.score,
            message=candidate.message,
            metadata=candidate.metadata,
        )

    return {"zones": len(stored_zones), "signals": len(signal_candidates)}

