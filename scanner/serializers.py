from __future__ import annotations

from rest_framework import serializers

from scanner.models import Candle, EmailRecipient, Instrument, ReportRun, Signal, Watchlist, WatchlistItem, Zone


class InstrumentSerializer(serializers.ModelSerializer):
    latest_close = serializers.SerializerMethodField()
    latest_date = serializers.SerializerMethodField()

    class Meta:
        model = Instrument
        fields = [
            "instrument_key",
            "trading_symbol",
            "name",
            "isin",
            "segment",
            "exchange",
            "sector",
            "mtf_enabled",
            "mtf_bracket",
            "active",
            "latest_close",
            "latest_date",
        ]

    def get_latest_close(self, obj: Instrument):
        candle = obj.candles.filter(timeframe=Candle.DAILY).order_by("-trade_date").first()
        return candle.close if candle else None

    def get_latest_date(self, obj: Instrument):
        candle = obj.candles.filter(timeframe=Candle.DAILY).order_by("-trade_date").first()
        return candle.trade_date if candle else None


class CandleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Candle
        fields = ["timeframe", "trade_date", "open", "high", "low", "close", "volume"]


class ZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Zone
        fields = [
            "id",
            "kind",
            "timeframe",
            "lower",
            "upper",
            "center",
            "strength_score",
            "touch_count",
            "first_touch_date",
            "last_touch_date",
            "source_timeframes",
            "is_52_week",
            "is_all_time",
            "latest_close_at_calc",
            "distance_pct",
            "metadata",
        ]


class SignalSerializer(serializers.ModelSerializer):
    instrument = InstrumentSerializer(read_only=True)
    zone = ZoneSerializer(read_only=True)

    class Meta:
        model = Signal
        fields = ["id", "instrument", "zone", "signal_type", "trade_date", "price", "score", "message", "metadata"]


class WatchlistItemSerializer(serializers.ModelSerializer):
    instrument = InstrumentSerializer(read_only=True)
    instrument_key = serializers.CharField(write_only=True)

    class Meta:
        model = WatchlistItem
        fields = ["id", "instrument", "instrument_key", "notes", "added_at"]

    def create(self, validated_data):
        instrument_key = validated_data.pop("instrument_key")
        instrument = Instrument.objects.get(pk=instrument_key)
        return WatchlistItem.objects.create(instrument=instrument, **validated_data)


class WatchlistSerializer(serializers.ModelSerializer):
    items = WatchlistItemSerializer(many=True, read_only=True)
    count = serializers.SerializerMethodField()

    class Meta:
        model = Watchlist
        fields = ["id", "name", "description", "count", "items", "created_at", "updated_at"]

    def get_count(self, obj: Watchlist) -> int:
        return obj.items.count()


class ReportRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportRun
        fields = ["id", "run_date", "status", "subject", "html", "text", "signal_count", "sent_at", "metadata", "created_at"]


class EmailRecipientSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailRecipient
        fields = ["id", "email", "name", "active", "created_at"]

