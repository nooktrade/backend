from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from scanner.models import Candle, Instrument, Watchlist
from scanner.services.analysis import compute_and_store_for_instrument


class ApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.instrument = Instrument.objects.create(
            instrument_key="NSE_EQ|TEST00000001",
            trading_symbol="TEST",
            name="Test Industries",
            isin="TEST00000001",
            mtf_enabled=True,
            active=True,
        )
        start = date(2025, 1, 1)
        for index in range(80):
            price = Decimal("100") + Decimal(index % 18)
            Candle.objects.create(
                instrument=self.instrument,
                timeframe=Candle.DAILY,
                trade_date=start + timedelta(days=index),
                open=price,
                high=price + Decimal("2"),
                low=price - Decimal("2"),
                close=price + Decimal("0.5"),
                volume=1_000_000 + index,
            )
        compute_and_store_for_instrument(self.instrument)

    def test_scanner_endpoint_returns_rows(self):
        response = self.client.get("/api/scanner")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["instrument"]["trading_symbol"], "TEST")

    def test_stock_candles_endpoint(self):
        response = self.client.get(f"/api/stocks/{self.instrument.instrument_key}/candles")
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.data), 20)

    def test_watchlist_crud(self):
        watchlist = Watchlist.objects.create(name="Swing")
        response = self.client.post(f"/api/watchlists/{watchlist.id}/items/", {"instrument_key": self.instrument.instrument_key}, format="json")
        self.assertEqual(response.status_code, 201)
        list_response = self.client.get("/api/watchlists/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data[0]["count"], 1)

