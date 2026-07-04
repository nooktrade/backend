from django.core.management.base import BaseCommand
from django.utils import timezone

from scanner.models import Instrument, JobRun
from scanner.services.upstox import UpstoxClient


class Command(BaseCommand):
    help = "Download Upstox MTF instruments and upsert the MTF-only universe."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=0, help="Limit rows for a dry/smoke run.")

    def handle(self, *args, **options):
        job = JobRun.objects.create(job_name="sync_instruments")
        try:
            client = UpstoxClient()
            payload = client.fetch_mtf_instruments()
            limit = options["limit"]
            created = updated = skipped = 0
            seen = set()

            for row in payload:
                if limit and created + updated >= limit:
                    break
                if row.get("segment") != "NSE_EQ":
                    skipped += 1
                    continue
                if row.get("instrument_type") not in {"EQ", "BE"}:
                    skipped += 1
                    continue
                instrument_key = row.get("instrument_key")
                if not instrument_key:
                    skipped += 1
                    continue
                seen.add(instrument_key)
                defaults = {
                    "trading_symbol": row.get("trading_symbol") or row.get("short_name") or instrument_key,
                    "name": row.get("name") or row.get("short_name") or instrument_key,
                    "isin": row.get("isin") or "",
                    "segment": row.get("segment") or "NSE_EQ",
                    "exchange": row.get("exchange") or "NSE",
                    "instrument_type": row.get("instrument_type") or "EQ",
                    "tick_size": row.get("tick_size") or 0,
                    "lot_size": int(row.get("lot_size") or 1),
                    "mtf_enabled": bool(row.get("mtf_enabled", True)),
                    "mtf_bracket": row.get("mtf_bracket") or None,
                    "active": True,
                    "last_synced_at": timezone.now(),
                }
                _, was_created = Instrument.objects.update_or_create(instrument_key=instrument_key, defaults=defaults)
                created += int(was_created)
                updated += int(not was_created)

            if seen and not limit:
                Instrument.objects.filter(mtf_enabled=True).exclude(instrument_key__in=seen).update(active=False)
            job.status = JobRun.SUCCESS
            job.finished_at = timezone.now()
            job.metadata = {"created": created, "updated": updated, "skipped": skipped}
            job.save(update_fields=["status", "finished_at", "metadata"])
            self.stdout.write(self.style.SUCCESS(f"Created {created}, updated {updated}, skipped {skipped}"))
        except Exception as exc:
            job.status = JobRun.FAILED
            job.finished_at = timezone.now()
            job.message = str(exc)
            job.save(update_fields=["status", "finished_at", "message"])
            raise

