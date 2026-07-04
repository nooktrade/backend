from datetime import date
from unittest.mock import Mock, patch
import gzip
import json

from django.test import SimpleTestCase, override_settings

from scanner.services.upstox import UpstoxClient


class UpstoxClientTests(SimpleTestCase):
    @override_settings(UPSTOX_MTF_INSTRUMENTS_URL="https://example.test/MTF.json.gz")
    @patch("scanner.services.upstox.requests.get")
    def test_fetch_mtf_instruments_reads_gzip_json(self, get):
        payload = [{"instrument_key": "NSE_EQ|INE002A01018", "segment": "NSE_EQ"}]
        response = Mock()
        response.content = gzip.compress(json.dumps(payload).encode("utf-8"))
        response.raise_for_status = Mock()
        get.return_value = response

        instruments = UpstoxClient(access_token="").fetch_mtf_instruments()

        self.assertEqual(instruments[0]["instrument_key"], "NSE_EQ|INE002A01018")

    @patch("scanner.services.upstox.requests.get")
    def test_fetch_historical_daily_parses_candles(self, get):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {
            "status": "success",
            "data": {"candles": [["2025-01-02T00:00:00+05:30", 10, 12, 9, 11, 1000, 0]]},
        }
        get.return_value = response

        candles = UpstoxClient(access_token="token").fetch_historical_daily(
            "NSE_EQ|INE002A01018", date(2025, 1, 1), date(2025, 1, 3)
        )

        self.assertEqual(candles[0]["trade_date"], date(2025, 1, 2))
        self.assertEqual(candles[0]["volume"], 1000)

