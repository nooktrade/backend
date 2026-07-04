from django.contrib import admin

from .models import (
    Candle,
    EmailRecipient,
    Instrument,
    JobRun,
    ReportRun,
    Signal,
    Watchlist,
    WatchlistItem,
    Zone,
)


@admin.register(Instrument)
class InstrumentAdmin(admin.ModelAdmin):
    list_display = ("trading_symbol", "name", "instrument_key", "mtf_enabled", "active")
    search_fields = ("trading_symbol", "name", "instrument_key", "isin")
    list_filter = ("exchange", "segment", "mtf_enabled", "active")


@admin.register(Candle)
class CandleAdmin(admin.ModelAdmin):
    list_display = ("instrument", "timeframe", "trade_date", "close", "volume")
    list_filter = ("timeframe", "source")
    search_fields = ("instrument__trading_symbol", "instrument__instrument_key")


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ("instrument", "kind", "timeframe", "lower", "upper", "strength_score", "touch_count")
    list_filter = ("kind", "timeframe", "is_52_week", "is_all_time")
    search_fields = ("instrument__trading_symbol", "instrument__instrument_key")


@admin.register(Signal)
class SignalAdmin(admin.ModelAdmin):
    list_display = ("instrument", "signal_type", "trade_date", "price", "score")
    list_filter = ("signal_type", "trade_date")
    search_fields = ("instrument__trading_symbol", "message")


class WatchlistItemInline(admin.TabularInline):
    model = WatchlistItem
    extra = 0


@admin.register(Watchlist)
class WatchlistAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at", "updated_at")
    inlines = [WatchlistItemInline]


admin.site.register(EmailRecipient)
admin.site.register(ReportRun)
admin.site.register(JobRun)

