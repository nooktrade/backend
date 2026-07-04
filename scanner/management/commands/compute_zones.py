from django.core.management.base import BaseCommand
from django.utils import timezone

from scanner.models import Instrument, JobRun
from scanner.services.analysis import compute_and_store_for_instrument


class Command(BaseCommand):
    help = "Compute scored support/resistance zones and EOD signals."

    def add_arguments(self, parser):
        parser.add_argument("--instrument-key", action="append", default=[], help="Specific instrument key. Repeatable.")
        parser.add_argument("--limit", type=int, default=0, help="Limit active MTF instruments.")

    def handle(self, *args, **options):
        job = JobRun.objects.create(job_name="compute_zones")
        try:
            instruments = Instrument.objects.filter(active=True, mtf_enabled=True).order_by("trading_symbol")
            if options["instrument_key"]:
                instruments = instruments.filter(instrument_key__in=options["instrument_key"])
            if options["limit"]:
                instruments = instruments[: options["limit"]]

            total_zones = total_signals = instrument_count = 0
            for instrument in instruments:
                result = compute_and_store_for_instrument(instrument)
                instrument_count += 1
                total_zones += result["zones"]
                total_signals += result["signals"]
                self.stdout.write(f"{instrument.trading_symbol}: {result['zones']} zones, {result['signals']} signals")

            job.status = JobRun.SUCCESS
            job.finished_at = timezone.now()
            job.metadata = {"instruments": instrument_count, "zones": total_zones, "signals": total_signals}
            job.save(update_fields=["status", "finished_at", "metadata"])
            self.stdout.write(self.style.SUCCESS(f"Computed {total_zones} zones and {total_signals} signals"))
        except Exception as exc:
            job.status = JobRun.FAILED
            job.finished_at = timezone.now()
            job.message = str(exc)
            job.save(update_fields=["status", "finished_at", "message"])
            raise

