from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable


@dataclass(frozen=True)
class CandlePoint:
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int = 0


@dataclass(frozen=True)
class Pivot:
    kind: str
    timeframe: str
    trade_date: date
    price: float
    volume: int
    flags: frozenset[str] = frozenset()


@dataclass
class ZoneCandidate:
    kind: str
    timeframe: str
    lower: float
    upper: float
    center: float
    strength_score: float
    touch_count: int
    first_touch_date: date | None
    last_touch_date: date | None
    source_timeframes: list[str]
    is_52_week: bool = False
    is_all_time: bool = False
    latest_close_at_calc: float | None = None
    distance_pct: float | None = None
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SignalCandidate:
    signal_type: str
    trade_date: date
    price: float
    score: float
    message: str
    zone: ZoneCandidate | None = None
    metadata: dict = field(default_factory=dict)


TIMEFRAME_WEIGHTS = {"daily": 1.0, "weekly": 2.0, "monthly": 3.0}
PIVOT_WINDOWS = {"daily": 5, "weekly": 3, "monthly": 2}


def compute_atr(candles: list[CandlePoint], period: int = 14) -> float:
    if len(candles) < 2:
        return 0.0
    true_ranges: list[float] = []
    for previous, current in zip(candles, candles[1:]):
        true_ranges.append(
            max(
                current.high - current.low,
                abs(current.high - previous.close),
                abs(current.low - previous.close),
            )
        )
    sample = true_ranges[-period:] if len(true_ranges) >= period else true_ranges
    return sum(sample) / len(sample) if sample else 0.0


def detect_pivots(candles: list[CandlePoint], timeframe: str, left_right: int | None = None) -> list[Pivot]:
    window = left_right if left_right is not None else PIVOT_WINDOWS.get(timeframe, 5)
    if len(candles) < window * 2 + 1:
        return []

    pivots: list[Pivot] = []
    for index in range(window, len(candles) - window):
        current = candles[index]
        slice_ = candles[index - window : index + window + 1]
        highs = [c.high for c in slice_]
        lows = [c.low for c in slice_]

        if current.high == max(highs) and highs.count(current.high) == 1:
            pivots.append(Pivot("resistance", timeframe, current.trade_date, current.high, current.volume))
        if current.low == min(lows) and lows.count(current.low) == 1:
            pivots.append(Pivot("support", timeframe, current.trade_date, current.low, current.volume))
    return pivots


def _avg(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def _extreme_pivots(daily: list[CandlePoint]) -> list[Pivot]:
    if not daily:
        return []

    recent = daily[-252:] if len(daily) >= 252 else daily
    high_52 = max(recent, key=lambda candle: candle.high)
    low_52 = min(recent, key=lambda candle: candle.low)
    high_all = max(daily, key=lambda candle: candle.high)
    low_all = min(daily, key=lambda candle: candle.low)

    return [
        Pivot("resistance", "daily", high_52.trade_date, high_52.high, high_52.volume, frozenset({"52_week"})),
        Pivot("support", "daily", low_52.trade_date, low_52.low, low_52.volume, frozenset({"52_week"})),
        Pivot("resistance", "monthly", high_all.trade_date, high_all.high, high_all.volume, frozenset({"all_time"})),
        Pivot("support", "monthly", low_all.trade_date, low_all.low, low_all.volume, frozenset({"all_time"})),
    ]


def _cluster_width(latest_close: float, atr: float) -> float:
    return max(abs(latest_close) * 0.01, atr * 0.5, 0.05)


def _score_cluster(
    pivots: list[Pivot],
    latest_date: date,
    avg_volume_20: float,
    is_52_week: bool,
    is_all_time: bool,
) -> float:
    timeframe_score = sum(TIMEFRAME_WEIGHTS.get(pivot.timeframe, 1.0) for pivot in pivots) * 10
    touch_score = min(len(pivots), 10) * 7
    most_recent = max(pivot.trade_date for pivot in pivots)
    days_since = max((latest_date - most_recent).days, 0)
    recency_score = max(0.0, 35.0 - days_since / 8.0)
    avg_pivot_volume = _avg(pivot.volume for pivot in pivots)
    volume_score = min(18.0, (avg_pivot_volume / avg_volume_20) * 8) if avg_volume_20 else 0.0
    level_bonus = (12.0 if is_52_week else 0.0) + (16.0 if is_all_time else 0.0)
    return round(timeframe_score + touch_score + recency_score + volume_score + level_bonus, 2)


def _cluster_kind(
    pivots: list[Pivot],
    kind: str,
    latest_close: float,
    latest_date: date,
    atr: float,
    avg_volume_20: float,
) -> list[ZoneCandidate]:
    width = _cluster_width(latest_close, atr)
    kind_pivots = sorted([pivot for pivot in pivots if pivot.kind == kind], key=lambda pivot: pivot.price)
    clusters: list[list[Pivot]] = []

    for pivot in kind_pivots:
        if not clusters:
            clusters.append([pivot])
            continue
        current_center = _avg(item.price for item in clusters[-1])
        if abs(pivot.price - current_center) <= width:
            clusters[-1].append(pivot)
        else:
            clusters.append([pivot])

    zones: list[ZoneCandidate] = []
    for cluster in clusters:
        weights = [TIMEFRAME_WEIGHTS.get(pivot.timeframe, 1.0) for pivot in cluster]
        total_weight = sum(weights) or 1.0
        center = sum(pivot.price * weight for pivot, weight in zip(cluster, weights)) / total_weight
        source_timeframes = sorted({pivot.timeframe for pivot in cluster}, key=lambda tf: TIMEFRAME_WEIGHTS.get(tf, 0))
        timeframe = max(source_timeframes, key=lambda tf: TIMEFRAME_WEIGHTS.get(tf, 0))
        is_52_week = any("52_week" in pivot.flags for pivot in cluster)
        is_all_time = any("all_time" in pivot.flags for pivot in cluster)
        lower = center - width / 2
        upper = center + width / 2
        score = _score_cluster(cluster, latest_date, avg_volume_20, is_52_week, is_all_time)
        zones.append(
            ZoneCandidate(
                kind=kind,
                timeframe=timeframe,
                lower=round(lower, 4),
                upper=round(upper, 4),
                center=round(center, 4),
                strength_score=score,
                touch_count=len(cluster),
                first_touch_date=min(pivot.trade_date for pivot in cluster),
                last_touch_date=max(pivot.trade_date for pivot in cluster),
                source_timeframes=source_timeframes,
                is_52_week=is_52_week,
                is_all_time=is_all_time,
                latest_close_at_calc=round(latest_close, 4),
                distance_pct=round(((center - latest_close) / latest_close) * 100, 3) if latest_close else None,
                metadata={
                    "width": round(width, 4),
                    "pivot_dates": [pivot.trade_date.isoformat() for pivot in cluster],
                    "pivot_prices": [round(pivot.price, 4) for pivot in cluster],
                },
            )
        )
    return zones


def build_zones(
    daily: list[CandlePoint],
    weekly: list[CandlePoint] | None = None,
    monthly: list[CandlePoint] | None = None,
    max_per_kind: int = 8,
) -> list[ZoneCandidate]:
    weekly = weekly or []
    monthly = monthly or []
    if len(daily) < 20:
        return []

    latest = daily[-1]
    atr = compute_atr(daily)
    avg_volume_20 = _avg(candle.volume for candle in daily[-20:])
    pivots = (
        detect_pivots(daily, "daily")
        + detect_pivots(weekly, "weekly")
        + detect_pivots(monthly, "monthly")
        + _extreme_pivots(daily)
    )
    supports = _cluster_kind(pivots, "support", latest.close, latest.trade_date, atr, avg_volume_20)
    resistances = _cluster_kind(pivots, "resistance", latest.close, latest.trade_date, atr, avg_volume_20)

    selected: list[ZoneCandidate] = []
    for kind_zones, side in ((supports, "support"), (resistances, "resistance")):
        if side == "support":
            directional = [zone for zone in kind_zones if zone.center <= latest.close or zone.upper >= latest.close]
        else:
            directional = [zone for zone in kind_zones if zone.center >= latest.close or zone.lower <= latest.close]
        extreme = [zone for zone in kind_zones if zone.is_52_week or zone.is_all_time]
        ranked = sorted(directional, key=lambda zone: zone.strength_score, reverse=True)[:max_per_kind]
        by_key = {(round(zone.center, 2), zone.kind): zone for zone in ranked + extreme}
        selected.extend(sorted(by_key.values(), key=lambda zone: zone.strength_score, reverse=True))

    return sorted(selected, key=lambda zone: (zone.kind, -zone.strength_score, abs(zone.distance_pct or 0)))


def build_signals(daily: list[CandlePoint], zones: list[ZoneCandidate]) -> list[SignalCandidate]:
    if len(daily) < 20:
        return []

    latest = daily[-1]
    previous = daily[-2]
    atr = compute_atr(daily)
    near_threshold = max(latest.close * 0.0075, atr * 0.5)
    breakout_clearance = atr * 0.25
    avg_volume_20 = _avg(candle.volume for candle in daily[-20:])
    volume_confirmed = bool(avg_volume_20 and latest.volume >= avg_volume_20 * 1.2)
    signals: list[SignalCandidate] = []

    for zone in zones:
        if zone.kind == "support":
            if zone.lower - near_threshold <= latest.close <= zone.upper + near_threshold:
                signals.append(
                    SignalCandidate(
                        "near_support",
                        latest.trade_date,
                        latest.close,
                        round(zone.strength_score + max(0, 20 - abs(zone.distance_pct or 0)), 2),
                        f"{latest.close:.2f} is testing support {zone.lower:.2f}-{zone.upper:.2f}",
                        zone,
                        {"near_threshold": round(near_threshold, 4)},
                    )
                )
            if latest.close < zone.lower - breakout_clearance and previous.close >= zone.lower and volume_confirmed:
                signals.append(
                    SignalCandidate(
                        "breakdown",
                        latest.trade_date,
                        latest.close,
                        round(zone.strength_score + 25, 2),
                        f"Close broke below support {zone.lower:.2f}-{zone.upper:.2f} on volume",
                        zone,
                        {"volume_ratio": round(latest.volume / avg_volume_20, 2), "atr": round(atr, 4)},
                    )
                )
        else:
            if zone.lower - near_threshold <= latest.close <= zone.upper + near_threshold:
                signals.append(
                    SignalCandidate(
                        "near_resistance",
                        latest.trade_date,
                        latest.close,
                        round(zone.strength_score + max(0, 20 - abs(zone.distance_pct or 0)), 2),
                        f"{latest.close:.2f} is pressing resistance {zone.lower:.2f}-{zone.upper:.2f}",
                        zone,
                        {"near_threshold": round(near_threshold, 4)},
                    )
                )
            if latest.close > zone.upper + breakout_clearance and previous.close <= zone.upper and volume_confirmed:
                signals.append(
                    SignalCandidate(
                        "breakout",
                        latest.trade_date,
                        latest.close,
                        round(zone.strength_score + 25, 2),
                        f"Close cleared resistance {zone.lower:.2f}-{zone.upper:.2f} on volume",
                        zone,
                        {"volume_ratio": round(latest.volume / avg_volume_20, 2), "atr": round(atr, 4)},
                    )
                )

    recent = daily[-252:] if len(daily) >= 252 else daily
    high_52 = max(candle.high for candle in recent)
    low_52 = min(candle.low for candle in recent)
    high_all = max(candle.high for candle in daily)
    low_all = min(candle.low for candle in daily)

    if latest.close >= high_52 * 0.995:
        signals.append(
            SignalCandidate("52_week_high", latest.trade_date, latest.close, 85, "Close is within 0.5% of 52-week high", metadata={"level": high_52})
        )
    if latest.close <= low_52 * 1.005:
        signals.append(
            SignalCandidate("52_week_low", latest.trade_date, latest.close, 85, "Close is within 0.5% of 52-week low", metadata={"level": low_52})
        )
    if latest.close >= high_all * 0.995:
        signals.append(
            SignalCandidate("all_time_high", latest.trade_date, latest.close, 95, "Close is within 0.5% of all-time high", metadata={"level": high_all})
        )
    if latest.close <= low_all * 1.005:
        signals.append(
            SignalCandidate("all_time_low", latest.trade_date, latest.close, 95, "Close is within 0.5% of all-time low", metadata={"level": low_all})
        )

    return sorted(signals, key=lambda signal: signal.score, reverse=True)

