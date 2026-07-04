from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from scanner.models import Candle, Instrument, JobRun
from scanner.services.candles import sync_derived_timeframes
from scanner.services.upstox import UpstoxClient


class Command(BaseCommand):
    help = "Fetch Upstox daily candles and derive weekly/monthly candles."

    def add_arguments(self, parser):
        parser.add_argument("--instrument-key", action="append", default=[], help="Specific instrument key. Repeatable.")
        parser.add_argument("--limit", type=int, default=0, help="Limit active MTF instruments.")
        parser.add_argument("--from", dest="from_date", default="", help="YYYY-MM-DD start date.")
        parser.add_argument("--to", dest="to_date", default="", help="YYYY-MM-DD end date.")
        parser.add_argument("--years", type=int, default=3, help="Backfill years when --from is omitted.")

    def handle(self, *args, **options):
        job = JobRun.objects.create(job_name="sync_candles")
        try:
            to_date = date.fromisoformat(options["to_date"]) if options["to_date"] else timezone.localdate()
            from_date = (
                date.fromisoformat(options["from_date"])
                if options["from_date"]
                else to_date - timedelta(days=365 * options["years"])
            )
            if from_date > to_date:
                raise CommandError("--from cannot be after --to")

            instruments = Instrument.objects.filter(active=True, mtf_enabled=True).order_by("trading_symbol")
            if options["instrument_key"]:
                instruments = instruments.filter(instrument_key__in=options["instrument_key"])
            if options["limit"]:
                instruments = instruments[: options["limit"]]

            client = UpstoxClient()
            instrument_count = candle_count = 0
            for instrument in instruments:
                rows = client.fetch_historical_daily(instrument.instrument_key, from_date, to_date)
                for row in rows:
                    Candle.objects.update_or_create(
                        instrument=instrument,
                        timeframe=Candle.DAILY,
                        trade_date=row["trade_date"],
                        defaults={
                            "open": Decimal(row["open"]),
                            "high": Decimal(row["high"]),
                            "low": Decimal(row["low"]),
                            "close": Decimal(row["close"]),
                            "volume": row["volume"],
                            "source": "upstox",
                        },
                    )
                sync_derived_timeframes(instrument)
                instrument_count += 1
                candle_count += len(rows)
                self.stdout.write(f"{instrument.trading_symbol}: {len(rows)} daily candles")

            job.status = JobRun.SUCCESS
            job.finished_at = timezone.now()
            job.metadata = {"instruments": instrument_count, "daily_candles": candle_count}
            job.save(update_fields=["status", "finished_at", "metadata"])
            self.stdout.write(self.style.SUCCESS(f"Synced {candle_count} candles for {instrument_count} instruments"))
        except Exception as exc:
            job.status = JobRun.FAILED
            job.finished_at = timezone.now()
            job.message = str(exc)
            job.save(update_fields=["status", "finished_at", "message"])
            raise

