from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from scanner.views import (
    InstrumentListAPIView,
    MetaAPIView,
    ReportsDetailAPIView,
    ReportsLatestAPIView,
    ScannerAPIView,
    SettingsRecipientsAPIView,
    StockCandlesAPIView,
    StockSummaryAPIView,
    StockZonesAPIView,
    WatchlistViewSet,
)

router = DefaultRouter()
router.register("watchlists", WatchlistViewSet, basename="watchlist")

urlpatterns = [
    path("", include(router.urls)),
    path("meta", MetaAPIView.as_view(), name="meta"),
    path("instruments", InstrumentListAPIView.as_view(), name="instruments"),
    path("scanner", ScannerAPIView.as_view(), name="scanner"),
    path("reports/latest", ReportsLatestAPIView.as_view(), name="reports-latest"),
    path("reports/<int:report_id>", ReportsDetailAPIView.as_view(), name="reports-detail"),
    path("settings/recipients", SettingsRecipientsAPIView.as_view(), name="settings-recipients"),
    re_path(r"^stocks/(?P<instrument_key>[^/]+)/summary$", StockSummaryAPIView.as_view(), name="stock-summary"),
    re_path(r"^stocks/(?P<instrument_key>[^/]+)/candles$", StockCandlesAPIView.as_view(), name="stock-candles"),
    re_path(r"^stocks/(?P<instrument_key>[^/]+)/zones$", StockZonesAPIView.as_view(), name="stock-zones"),
]

