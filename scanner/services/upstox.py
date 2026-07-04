from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
import gzip
import json
from urllib.parse import quote

import requests
from django.conf import settings


class UpstoxError(RuntimeError):
    pass


class UpstoxClient:
    api_base = "https://api.upstox.com"

    def __init__(self, access_token: str | None = None) -> None:
        self.access_token = access_token if access_token is not None else settings.UPSTOX_ACCESS_TOKEN

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        return headers

    def fetch_mtf_instruments(self, url: str | None = None) -> list[dict]:
        url = url or settings.UPSTOX_MTF_INSTRUMENTS_URL
        response = requests.get(url, timeout=45)
        response.raise_for_status()
        content = response.content
        if content[:2] == b"\x1f\x8b":
            content = gzip.decompress(content)
        payload = json.loads(content.decode("utf-8"))
        if isinstance(payload, dict):
            payload = payload.get("data") or payload.get("instruments") or []
        if not isinstance(payload, list):
            raise UpstoxError("Unexpected MTF instruments payload")
        return payload

    def fetch_historical_daily(self, instrument_key: str, from_date: date, to_date: date) -> list[dict]:
        rows: list[dict] = []
        cursor = from_date
        while cursor <= to_date:
            chunk_to = min(cursor + timedelta(days=3650), to_date)
            rows.extend(self._fetch_historical_daily_chunk(instrument_key, cursor, chunk_to))
            cursor = chunk_to + timedelta(days=1)
        unique = {row["trade_date"]: row for row in rows}
        return [unique[key] for key in sorted(unique)]

    def _fetch_historical_daily_chunk(self, instrument_key: str, from_date: date, to_date: date) -> list[dict]:
        encoded_key = quote(instrument_key, safe="")
        url = f"{self.api_base}/v3/historical-candle/{encoded_key}/days/1/{to_date.isoformat()}/{from_date.isoformat()}"
        response = requests.get(url, headers=self._headers(), timeout=45)
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "success":
            raise UpstoxError(f"Historical candle request failed for {instrument_key}")
        candles = payload.get("data", {}).get("candles", [])
        parsed = []
        for candle in candles:
            timestamp = str(candle[0])
            trade_date = datetime.fromisoformat(timestamp).date()
            parsed.append(
                {
                    "trade_date": trade_date,
                    "open": Decimal(str(candle[1])),
                    "high": Decimal(str(candle[2])),
                    "low": Decimal(str(candle[3])),
                    "close": Decimal(str(candle[4])),
                    "volume": int(candle[5] or 0),
                }
            )
        return parsed

