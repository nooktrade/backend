from datetime import date, timedelta
import math

from django.test import SimpleTestCase

from scanner.services.zone_engine import CandlePoint, build_signals, build_zones, compute_atr, detect_pivots


def make_candles(count=90, breakout=False):
    start = date(2025, 1, 1)
    candles = []
    for index in range(count):
        base = 100 + math.sin(index / 5) * 7 + index * 0.08
        if breakout and index == count - 1:
            base = 122
        candles.append(
            CandlePoint(
                trade_date=start + timedelta(days=index),
                open=base - 0.6,
                high=base + 1.4,
                low=base - 1.6,
                close=base,
                volume=1_000_000 + index * 1000 + (800_000 if breakout and index == count - 1 else 0),
            )
        )
    return candles


class ZoneEngineTests(SimpleTestCase):
    def test_detects_pivots(self):
        candles = make_candles()
        pivots = detect_pivots(candles, "daily", left_right=3)
        self.assertTrue(any(pivot.kind == "support" for pivot in pivots))
        self.assertTrue(any(pivot.kind == "resistance" for pivot in pivots))

    def test_atr_uses_true_range(self):
        candles = make_candles(20)
        self.assertGreater(compute_atr(candles), 0)

    def test_builds_scored_zones(self):
        daily = make_candles(160)
        zones = build_zones(daily)
        self.assertTrue(zones)
        self.assertTrue(all(zone.strength_score > 0 for zone in zones))
        self.assertTrue(any(zone.kind == "support" for zone in zones))

    def test_generates_near_zone_signal(self):
        daily = make_candles(160)
        zones = build_zones(daily)
        support = next(zone for zone in zones if zone.kind == "support")
        adjusted = daily[:-1] + [
            CandlePoint(daily[-1].trade_date, support.center, support.upper, support.lower, support.center, daily[-1].volume)
        ]
        signals = build_signals(adjusted, zones)
        self.assertTrue(any(signal.signal_type == "near_support" for signal in signals))

    def test_generates_breakout_with_volume_confirmation(self):
        daily = make_candles(180)
        zones = build_zones(daily)
        resistance = max((zone for zone in zones if zone.kind == "resistance"), key=lambda zone: zone.center)
        adjusted = daily[:-2] + [
            CandlePoint(daily[-2].trade_date, resistance.center, resistance.upper, resistance.lower, resistance.upper - 0.1, 1_000_000),
            CandlePoint(daily[-1].trade_date, resistance.upper + 3, resistance.upper + 5, resistance.upper + 1, resistance.upper + 4, 3_000_000),
        ]
        signals = build_signals(adjusted, zones)
        self.assertTrue(any(signal.signal_type == "breakout" for signal in signals))

