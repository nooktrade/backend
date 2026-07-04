from django.core.management.base import BaseCommand
from django.utils import timezone

from scanner.services.reports import build_and_send_daily_report


class Command(BaseCommand):
    help = "Build and send the end-of-day MTF alert report."

    def add_arguments(self, parser):
        parser.add_argument("--date", dest="run_date", default="", help="Report run date, YYYY-MM-DD. Defaults to local date.")
        parser.add_argument("--allow-stale", action="store_true", help="Use the latest available candle instead of requiring today's candle.")
        parser.add_argument("--to", dest="to_email", default="", help="Optional one-off recipient.")

    def handle(self, *args, **options):
        run_date = timezone.datetime.fromisoformat(options["run_date"]).date() if options["run_date"] else timezone.localdate()
        report = build_and_send_daily_report(
            report_date=run_date,
            allow_stale=options["allow_stale"],
            to_email=options["to_email"] or None,
        )
        self.stdout.write(self.style.SUCCESS(f"Report {report.id} {report.status}: {report.subject}"))
