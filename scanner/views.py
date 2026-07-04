from __future__ import annotations

from django.db.models import Max, Q
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from scanner.models import Candle, EmailRecipient, Instrument, ReportRun, Signal, Watchlist, WatchlistItem, Zone
from scanner.serializers import (
    CandleSerializer,
    EmailRecipientSerializer,
    InstrumentSerializer,
    ReportRunSerializer,
    WatchlistItemSerializer,
    WatchlistSerializer,
    ZoneSerializer,
)


def _latest_daily_candle(instrument: Instrument) -> Candle | None:
    return instrument.candles.filter(timeframe=Candle.DAILY).order_by("-trade_date").first()


def _nearest_zones(instrument: Instrument, price: float) -> tuple[Zone | None, Zone | None]:
    zones = instrument.zones.all()
    support = (
        zones.filter(kind=Zone.SUPPORT, center__lte=price)
        .order_by("-center", "-strength_score")
        .first()
        or zones.filter(kind=Zone.SUPPORT).order_by("distance_pct").first()
    )
    resistance = (
        zones.filter(kind=Zone.RESISTANCE, center__gte=price)
        .order_by("center", "-strength_score")
        .first()
        or zones.filter(kind=Zone.RESISTANCE).order_by("distance_pct").first()
    )
    return support, resistance


def _scanner_row(instrument: Instrument, signal_type: str | None = None, min_score: float = 0) -> dict | None:
    candle = _latest_daily_candle(instrument)
    if not candle:
        return None
    signal_query = instrument.signals.filter(score__gte=min_score).select_related("zone")
    if signal_type:
        signal_query = signal_query.filter(signal_type=signal_type)
    latest_signal = signal_query.order_by("-trade_date", "-score").first()
    if signal_type and not latest_signal:
        return None

    price = float(candle.close)
    previous = instrument.candles.filter(timeframe=Candle.DAILY, trade_date__lt=candle.trade_date).order_by("-trade_date").first()
    change_pct = None
    if previous and previous.close:
        change_pct = round(((float(candle.close) - float(previous.close)) / float(previous.close)) * 100, 2)
    support, resistance = _nearest_zones(instrument, price)
    return {
        "instrument": InstrumentSerializer(instrument).data,
        "last_price": candle.close,
        "last_date": candle.trade_date,
        "change_pct": change_pct,
        "latest_signal": {
            "id": latest_signal.id,
            "signal_type": latest_signal.signal_type,
            "score": latest_signal.score,
            "message": latest_signal.message,
            "trade_date": latest_signal.trade_date,
        }
        if latest_signal
        else None,
        "nearest_support": ZoneSerializer(support).data if support else None,
        "nearest_resistance": ZoneSerializer(resistance).data if resistance else None,
    }


class InstrumentListAPIView(APIView):
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        limit = int(request.query_params.get("limit", "100"))
        queryset = Instrument.objects.filter(active=True, mtf_enabled=True)
        if search:
            queryset = queryset.filter(Q(trading_symbol__icontains=search) | Q(name__icontains=search) | Q(instrument_key__icontains=search))
        return Response(InstrumentSerializer(queryset.order_by("trading_symbol")[:limit], many=True).data)


class WatchlistViewSet(viewsets.ModelViewSet):
    queryset = Watchlist.objects.prefetch_related("items__instrument").all()
    serializer_class = WatchlistSerializer

    @action(detail=True, methods=["post"], url_path="items")
    def add_item(self, request, pk=None):
        watchlist = self.get_object()
        serializer = WatchlistItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instrument = get_object_or_404(Instrument, pk=serializer.validated_data["instrument_key"])
        item, _ = WatchlistItem.objects.update_or_create(
            watchlist=watchlist,
            instrument=instrument,
            defaults={"notes": serializer.validated_data.get("notes", "")},
        )
        return Response(WatchlistItemSerializer(item).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"items/(?P<instrument_key>[^/]+)")
    def remove_item(self, request, instrument_key=None, pk=None):
        watchlist = self.get_object()
        deleted, _ = WatchlistItem.objects.filter(watchlist=watchlist, instrument_id=instrument_key).delete()
        return Response({"deleted": deleted})


class StockSummaryAPIView(APIView):
    def get(self, request, instrument_key: str):
        instrument = get_object_or_404(Instrument, pk=instrument_key)
        latest_candle = _latest_daily_candle(instrument)
        zones = instrument.zones.order_by("-strength_score")[:16]
        signals = instrument.signals.order_by("-trade_date", "-score")[:12]
        support, resistance = (None, None)
        if latest_candle:
            support, resistance = _nearest_zones(instrument, float(latest_candle.close))
        return Response(
            {
                "instrument": InstrumentSerializer(instrument).data,
                "latest_candle": CandleSerializer(latest_candle).data if latest_candle else None,
                "nearest_support": ZoneSerializer(support).data if support else None,
                "nearest_resistance": ZoneSerializer(resistance).data if resistance else None,
                "zones": ZoneSerializer(zones, many=True).data,
                "signals": [
                    {
                        "id": signal.id,
                        "signal_type": signal.signal_type,
                        "trade_date": signal.trade_date,
                        "price": signal.price,
                        "score": signal.score,
                        "message": signal.message,
                        "zone": ZoneSerializer(signal.zone).data if signal.zone else None,
                    }
                    for signal in signals
                ],
            }
        )


class StockCandlesAPIView(APIView):
    def get(self, request, instrument_key: str):
        instrument = get_object_or_404(Instrument, pk=instrument_key)
        timeframe = request.query_params.get("timeframe", Candle.DAILY)
        limit = int(request.query_params.get("limit", "420"))
        candles = instrument.candles.filter(timeframe=timeframe).order_by("-trade_date")[:limit]
        candles = list(reversed(candles))
        return Response(CandleSerializer(candles, many=True).data)


class StockZonesAPIView(APIView):
    def get(self, request, instrument_key: str):
        instrument = get_object_or_404(Instrument, pk=instrument_key)
        timeframe = request.query_params.get("timeframe")
        zones = instrument.zones.all()
        if timeframe:
            zones = zones.filter(timeframe=timeframe)
        return Response(ZoneSerializer(zones.order_by("-strength_score"), many=True).data)


class ScannerAPIView(APIView):
    def get(self, request):
        signal_type = request.query_params.get("signal") or None
        timeframe = request.query_params.get("timeframe") or None
        watchlist_id = request.query_params.get("watchlist") or None
        search = request.query_params.get("search", "").strip()
        min_score = float(request.query_params.get("min_score", "0") or 0)
        limit = int(request.query_params.get("limit", "100"))

        instruments = Instrument.objects.filter(active=True, mtf_enabled=True)
        if search:
            instruments = instruments.filter(Q(trading_symbol__icontains=search) | Q(name__icontains=search))
        if watchlist_id:
            instruments = instruments.filter(watchlist_items__watchlist_id=watchlist_id)
        if timeframe:
            instruments = instruments.filter(zones__timeframe=timeframe).distinct()

        rows = []
        for instrument in instruments.order_by("trading_symbol").prefetch_related("zones", "signals")[:500]:
            row = _scanner_row(instrument, signal_type=signal_type, min_score=min_score)
            if row:
                rows.append(row)
        rows.sort(key=lambda row: row["latest_signal"]["score"] if row["latest_signal"] else 0, reverse=True)
        return Response({"count": len(rows), "results": rows[:limit]})


class ReportsLatestAPIView(APIView):
    def get(self, request):
        report = ReportRun.objects.order_by("-run_date").first()
        if not report:
            return Response({"detail": "No report has been generated yet."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ReportRunSerializer(report).data)


class ReportsDetailAPIView(APIView):
    def get(self, request, report_id: int):
        report = get_object_or_404(ReportRun, pk=report_id)
        return Response(ReportRunSerializer(report).data)


class SettingsRecipientsAPIView(APIView):
    def get(self, request):
        return Response(EmailRecipientSerializer(EmailRecipient.objects.all(), many=True).data)

    def post(self, request):
        serializer = EmailRecipientSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recipient = serializer.save()
        return Response(EmailRecipientSerializer(recipient).data, status=status.HTTP_201_CREATED)


class MetaAPIView(APIView):
    def get(self, request):
        latest_candle = Candle.objects.filter(timeframe=Candle.DAILY).aggregate(Max("trade_date"))["trade_date__max"]
        latest_signal = Signal.objects.aggregate(Max("trade_date"))["trade_date__max"]
        return Response(
            {
                "latest_candle_date": latest_candle,
                "latest_signal_date": latest_signal,
                "instrument_count": Instrument.objects.filter(active=True, mtf_enabled=True).count(),
                "signal_count": Signal.objects.count(),
                "zone_count": Zone.objects.count(),
            }
        )

