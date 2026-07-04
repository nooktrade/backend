from datetime import date, timedelta
from decimal import Decimal
import math

from django.core.management.base import BaseCommand

from scanner.models import Candle, Instrument, Watchlist, WatchlistItem
from scanner.services.analysis import compute_and_store_for_instrument
from scanner.services.candles import sync_derived_timeframes


DEMO_INSTRUMENTS = [
    ("NSE_EQ|INE002A01018", "RELIANCE", "Reliance Industries Ltd", 2860),
    ("NSE_EQ|INE467B01029", "TCS", "Tata Consultancy Services Ltd", 3920),
    ("NSE_EQ|INE040A01034", "HDFCBANK", "HDFC Bank Ltd", 1640),
    ("NSE_EQ|INE009A01021", "INFY", "Infosys Ltd", 1510),
    ("NSE_EQ|INE090A01021", "ICICIBANK", "ICICI Bank Ltd", 1175),
    ("NSE_EQ|INE062A01020", "SBIN", "State Bank of India", 825),
]


class Command(BaseCommand):
    help = "Seed deterministic demo MTF data so the app is usable without an Upstox token."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=420)

    def handle(self, *args, **options):
        days = options["days"]
        today = date.today()
        business_days = []
        cursor = today
        while len(business_days) < days:
            if cursor.weekday() < 5:
                business_days.append(cursor)
            cursor -= timedelta(days=1)
        business_days.reverse()

        watchlist, _ = Watchlist.objects.get_or_create(name="Core MTF", defaults={"description": "Seeded swing watchlist"})
        for instrument_key, symbol, name, base_price in DEMO_INSTRUMENTS:
            instrument, _ = Instrument.objects.update_or_create(
                instrument_key=instrument_key,
                defaults={
                    "trading_symbol": symbol,
                    "name": name,
                    "isin": instrument_key.split("|")[-1],
                    "segment": "NSE_EQ",
                    "exchange": "NSE",
                    "instrument_type": "EQ",
                    "tick_size": Decimal("0.05"),
                    "lot_size": 1,
                    "mtf_enabled": True,
                    "mtf_bracket": Decimal("25.00"),
                    "active": True,
                },
            )
            instrument.signals.all().delete()
            Candle.objects.filter(instrument=instrument).delete()
            symbol_bias = (len(symbol) % 5) * 0.0008
            for index, trade_date in enumerate(business_days):
                wave = math.sin(index / 13.0) * 0.045 + math.sin(index / 41.0) * 0.085
                trend = (index / max(days, 1)) * (0.11 + symbol_bias)
                shock = 0.0
                if symbol in {"RELIANCE", "ICICIBANK"} and index > days - 18:
                    shock = (index - (days - 18)) * 0.006
                if symbol in {"INFY"} and index > days - 14:
                    shock = -(index - (days - 14)) * 0.005
                close = base_price * (1 + wave + trend + shock)
                open_ = close * (1 + math.sin(index / 5.0) * 0.004)
                high = max(open_, close) * (1.006 + (index % 5) * 0.0007)
                low = min(open_, close) * (0.994 - (index % 3) * 0.0005)
                volume = int(900_000 + abs(math.sin(index / 9.0)) * 1_900_000 + (index % 11) * 42_000)
                if index > days - 4 and symbol in {"RELIANCE", "ICICIBANK", "INFY"}:
                    volume = int(volume * 1.55)
                Candle.objects.create(
                    instrument=instrument,
                    timeframe=Candle.DAILY,
                    trade_date=trade_date,
                    open=Decimal(str(round(open_, 4))),
                    high=Decimal(str(round(high, 4))),
                    low=Decimal(str(round(low, 4))),
                    close=Decimal(str(round(close, 4))),
                    volume=volume,
                    source="demo",
                )
            sync_derived_timeframes(instrument)
            compute_and_store_for_instrument(instrument)
            WatchlistItem.objects.get_or_create(watchlist=watchlist, instrument=instrument)
            self.stdout.write(f"Seeded {symbol}")
        self.stdout.write(self.style.SUCCESS("Demo MTF universe is ready"))
