from __future__ import annotations

from datetime import date

from django.core.mail import EmailMultiAlternatives
from django.db.models import Max
from django.utils import timezone

from scanner.models import Candle, EmailRecipient, ReportRun, Signal


def _signal_label(signal_type: str) -> str:
    return signal_type.replace("_", " ").replace("52 ", "52-").title()


def render_daily_report(report_date: date, signals: list[Signal]) -> tuple[str, str, str]:
    subject = f"MTF Zone Report - {report_date.isoformat()} - {len(signals)} signals"
    rows = []
    text_lines = [subject, ""]
    for index, signal in enumerate(signals, start=1):
        instrument = signal.instrument
        zone_text = ""
        if signal.zone:
            zone_text = f"{signal.zone.lower:.2f}-{signal.zone.upper:.2f}"
        rows.append(
            f"""
            <tr>
              <td>{index}</td>
              <td><strong>{instrument.trading_symbol}</strong><span>{instrument.name}</span></td>
              <td>{_signal_label(signal.signal_type)}</td>
              <td>{signal.price:.2f}</td>
              <td>{zone_text}</td>
              <td>{signal.score:.1f}</td>
              <td>{signal.message}</td>
            </tr>
            """
        )
        text_lines.append(
            f"{index}. {instrument.trading_symbol} | {_signal_label(signal.signal_type)} | "
            f"price {signal.price:.2f} | score {signal.score:.1f} | {signal.message}"
        )

    top_cards = "".join(
        f"""
        <div class="card">
          <span>{_signal_label(signal.signal_type)}</span>
          <strong>{signal.instrument.trading_symbol}</strong>
          <em>{signal.score:.1f}</em>
        </div>
        """
        for signal in signals[:4]
    )
    html = f"""
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        body {{ margin:0; background:#06111f; color:#edf6ff; font-family:Inter,Segoe UI,Arial,sans-serif; }}
        .wrap {{ max-width:1040px; margin:0 auto; padding:32px; }}
        .hero {{ border:1px solid #25496e; background:#0b1b2d; padding:28px; border-radius:8px; }}
        h1 {{ margin:0; font-size:28px; letter-spacing:0; }}
        .muted {{ color:#9db7cf; }}
        .grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin:24px 0; }}
        .card {{ border:1px solid #25496e; background:#102640; padding:16px; border-radius:8px; }}
        .card span {{ display:block; color:#9db7cf; font-size:12px; text-transform:uppercase; }}
        .card strong {{ display:block; font-size:22px; margin-top:8px; }}
        .card em {{ color:#f8d66d; font-style:normal; }}
        table {{ width:100%; border-collapse:collapse; background:#0b1b2d; border:1px solid #25496e; border-radius:8px; overflow:hidden; }}
        th,td {{ border-bottom:1px solid #1d3956; padding:12px; text-align:left; vertical-align:top; }}
        th {{ color:#bfdbfe; font-size:12px; text-transform:uppercase; }}
        td span {{ display:block; color:#9db7cf; font-size:12px; }}
      </style>
    </head>
    <body>
      <div class="wrap">
        <div class="hero">
          <p class="muted">MTF swing desk close report</p>
          <h1>{report_date.isoformat()} support/resistance map</h1>
          <p class="muted">{len(signals)} ranked signals from the MTF universe.</p>
        </div>
        <div class="grid">{top_cards}</div>
        <table>
          <thead>
            <tr><th>#</th><th>Stock</th><th>Signal</th><th>Close</th><th>Zone</th><th>Score</th><th>Read</th></tr>
          </thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
      </div>
    </body>
    </html>
    """
    return subject, html, "\n".join(text_lines)


def build_and_send_daily_report(report_date: date, allow_stale: bool = False, to_email: str | None = None) -> ReportRun:
    latest_candle_date = Candle.objects.filter(timeframe=Candle.DAILY).aggregate(Max("trade_date"))["trade_date__max"]
    if not latest_candle_date:
        report, _ = ReportRun.objects.update_or_create(
            run_date=report_date,
            defaults={"status": ReportRun.SKIPPED, "subject": "No candles available", "html": "", "text": "", "signal_count": 0},
        )
        return report
    if latest_candle_date != report_date and not allow_stale:
        report, _ = ReportRun.objects.update_or_create(
            run_date=report_date,
            defaults={
                "status": ReportRun.SKIPPED,
                "subject": "No fresh NSE candle available",
                "html": "",
                "text": "",
                "signal_count": 0,
                "metadata": {"latest_candle_date": latest_candle_date.isoformat()},
            },
        )
        return report

    signal_date = latest_candle_date if allow_stale else report_date
    signals = list(
        Signal.objects.filter(trade_date=signal_date)
        .select_related("instrument", "zone")
        .order_by("-score", "instrument__trading_symbol")[:80]
    )
    subject, html, text = render_daily_report(signal_date, signals)
    recipients = [to_email] if to_email else list(EmailRecipient.objects.filter(active=True).values_list("email", flat=True))
    status = ReportRun.SENT if recipients else ReportRun.SKIPPED
    report, _ = ReportRun.objects.update_or_create(
        run_date=report_date,
        defaults={
            "status": status,
            "subject": subject,
            "html": html,
            "text": text,
            "signal_count": len(signals),
            "sent_at": timezone.now() if recipients else None,
            "metadata": {"signal_date": signal_date.isoformat(), "recipient_count": len(recipients)},
        },
    )
    if recipients:
        email = EmailMultiAlternatives(subject=subject, body=text, to=recipients)
        email.attach_alternative(html, "text/html")
        email.send()
    return report
