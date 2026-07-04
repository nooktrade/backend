from datetime import time
import time as time_module

from django.core.management.base import BaseCommand
from django.utils import timezone

from scanner.models import ReportRun
from scanner.services.reports import build_and_send_daily_report


class Command(BaseCommand):
    help = "Run a lightweight EOD scheduler that sends the daily report around 16:05 IST on weekdays."

    def add_arguments(self, parser):
        parser.add_argument("--hour", type=int, default=16)
        parser.add_argument("--minute", type=int, default=5)
        parser.add_argument("--poll-seconds", type=int, default=60)

    def handle(self, *args, **options):
        target = time(options["hour"], options["minute"])
        self.stdout.write(self.style.SUCCESS(f"EOD scheduler waiting for {target.strftime('%H:%M')} IST"))
        while True:
            now = timezone.localtime()
            today = now.date()
            already_ran = ReportRun.objects.filter(run_date=today).exists()
            if now.weekday() < 5 and now.time().hour == target.hour and now.time().minute >= target.minute and not already_ran:
                report = build_and_send_daily_report(report_date=today)
                self.stdout.write(f"{now.isoformat()} report {report.id} {report.status}: {report.subject}")
            time_module.sleep(options["poll_seconds"])

