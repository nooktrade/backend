from __future__ import annotations

from collections import OrderedDict
from datetime import date
from decimal import Decimal

from scanner.models import Candle, Instrument
from scanner.services.zone_engine import CandlePoint


def to_point(candle: Candle) -> CandlePoint:
    return CandlePoint(
        trade_date=candle.trade_date,
        open=float(candle.open),
        high=float(candle.high),
        low=float(candle.low),
        close=float(candle.close),
        volume=candle.volume,
    )


def points_for_instrument(instrument: Instrument, timeframe: str = Candle.DAILY) -> list[CandlePoint]:
    candles = instrument.candles.filter(timeframe=timeframe).order_by("trade_date")
    return [to_point(candle) for candle in candles]


def _period_key(trade_date: date, timeframe: str) -> tuple[int, int]:
    if timeframe == Candle.WEEKLY:
        iso = trade_date.isocalendar()
        return (iso.year, iso.week)
    if timeframe == Candle.MONTHLY:
        return (trade_date.year, trade_date.month)
    raise ValueError(f"Unsupported derived timeframe: {timeframe}")


def resample_points(daily: list[CandlePoint], timeframe: str) -> list[CandlePoint]:
    grouped: OrderedDict[tuple[int, int], list[CandlePoint]] = OrderedDict()
    for candle in daily:
        grouped.setdefault(_period_key(candle.trade_date, timeframe), []).append(candle)

    resampled: list[CandlePoint] = []
    for candles in grouped.values():
        first = candles[0]
        last = candles[-1]
        resampled.append(
            CandlePoint(
                trade_date=last.trade_date,
                open=first.open,
                high=max(candle.high for candle in candles),
                low=min(candle.low for candle in candles),
                close=last.close,
                volume=sum(candle.volume for candle in candles),
            )
        )
    return resampled


def sync_derived_timeframes(instrument: Instrument) -> dict[str, int]:
    daily = points_for_instrument(instrument, Candle.DAILY)
    counts: dict[str, int] = {}
    for timeframe in (Candle.WEEKLY, Candle.MONTHLY):
        Candle.objects.filter(instrument=instrument, timeframe=timeframe).delete()
        rows = [
            Candle(
                instrument=instrument,
                timeframe=timeframe,
                trade_date=point.trade_date,
                open=Decimal(str(round(point.open, 4))),
                high=Decimal(str(round(point.high, 4))),
                low=Decimal(str(round(point.low, 4))),
                close=Decimal(str(round(point.close, 4))),
                volume=point.volume,
                source="derived",
            )
            for point in resample_points(daily, timeframe)
        ]
        Candle.objects.bulk_create(rows, batch_size=500)
        counts[timeframe] = len(rows)
    return counts

