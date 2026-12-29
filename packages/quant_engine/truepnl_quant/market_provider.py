"""MarketCandleProvider port with SeededFixtureCandleProvider and UpstoxBreezeLiveProvider."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from urllib.parse import quote

import httpx

from truepnl_contracts import MarketBar, load_market_bars

IST_OFFSET = timezone(timedelta(hours=5, minutes=30))

_UPSTOX_INDEX_BASE_KEY: dict[str, str] = {
    "NIFTY": "NSE_INDEX|Nifty 50",
    "BANKNIFTY": "NSE_INDEX|Nifty Bank",
    "FINNIFTY": "NSE_INDEX|Nifty Fin Service",
    "MIDCPNIFTY": "NSE_INDEX|NIFTY MID SELECT",
    "SENSEX": "BSE_INDEX|SENSEX",
    "BANKEX": "BSE_INDEX|BANKEX",
}


def parse_ist_datetime(ts_str: str) -> datetime:
    """Parse naive or timezone-aware ISO-8601 timestamp into IST (+05:30) datetime."""
    cleaned = ts_str.strip()
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST_OFFSET)
    return dt.astimezone(IST_OFFSET)


def format_ist_iso(dt: datetime) -> str:
    """Format datetime as canonical IST ISO-8601 string YYYY-MM-DDTHH:MM:SS+05:30."""
    ist_dt = dt.replace(tzinfo=IST_OFFSET) if dt.tzinfo is None else dt.astimezone(IST_OFFSET)
    return ist_dt.isoformat(timespec="seconds")


@runtime_checkable
class MarketCandleProvider(Protocol):
    """Port for deterministic local fixture or live Upstox Plus + ICICI Breeze candle retrieval."""

    def get_candles(
        self,
        instrument_key: str,
        *,
        start_ts_ist: str | None = None,
        end_ts_ist: str | None = None,
    ) -> list[MarketBar]:
        """Return chronologically sorted 1-minute MarketBar items for instrument_key."""
        ...

    def get_ltp_at_or_before(self, instrument_key: str, ts_ist: str) -> float | None:
        """Return exchange LTP at post time for fake-running-price verification."""
        ...


class SeededFixtureCandleProvider:
    """Deterministic offline candle provider backed by truepnl_contracts.load_market_bars()."""

    def __init__(
        self,
        seeds_dir: str | Path | None = None,
        bars_by_instrument: dict[str, list[MarketBar]] | None = None,
    ) -> None:
        raw_map = (
            bars_by_instrument
            if bars_by_instrument is not None
            else load_market_bars(seeds_dir=seeds_dir)
        )
        self._bars_by_inst: dict[str, list[MarketBar]] = {}
        for inst_key, bar_list in raw_map.items():
            one_min: list[MarketBar] = []
            sec_by_minute: dict[str, list[tuple[datetime, float]]] = {}
            for bar in bar_list:
                b_dt = parse_ist_datetime(bar.bar_ts_ist)
                if bar.interval == "1s":
                    minute_key = format_ist_iso(b_dt.replace(second=0, microsecond=0))
                    sec_by_minute.setdefault(minute_key, []).append((b_dt, bar.close))
                else:
                    norm_bar = bar.model_copy(update={"bar_ts_ist": format_ist_iso(b_dt)})
                    one_min.append(norm_bar)
            one_min.sort(key=lambda b: parse_ist_datetime(b.bar_ts_ist))
            if sec_by_minute:
                merged: list[MarketBar] = []
                for b in one_min:
                    if b.one_sec_prices is None and b.bar_ts_ist in sec_by_minute:
                        ticks = [
                            px
                            for _, px in sorted(sec_by_minute[b.bar_ts_ist], key=lambda x: x[0])
                        ]
                        merged.append(b.model_copy(update={"one_sec_prices": ticks}))
                    else:
                        merged.append(b)
                self._bars_by_inst[inst_key] = merged
            else:
                self._bars_by_inst[inst_key] = one_min

    def get_candles(
        self,
        instrument_key: str,
        *,
        start_ts_ist: str | None = None,
        end_ts_ist: str | None = None,
    ) -> list[MarketBar]:
        bars = self._bars_by_inst.get(instrument_key, [])
        if not bars:
            return []
        start_dt = parse_ist_datetime(start_ts_ist) if start_ts_ist is not None else None
        end_dt = parse_ist_datetime(end_ts_ist) if end_ts_ist is not None else None
        out: list[MarketBar] = []
        for bar in bars:
            b_dt = parse_ist_datetime(bar.bar_ts_ist)
            if start_dt is not None and b_dt < start_dt:
                continue
            if end_dt is not None and b_dt > end_dt:
                continue
            out.append(bar)
        return out

    def get_ltp_at_or_before(self, instrument_key: str, ts_ist: str) -> float | None:
        bars = self._bars_by_inst.get(instrument_key, [])
        if not bars:
            return None
        target_dt = parse_ist_datetime(ts_ist)
        latest_same_day_close: float | None = None
        for bar in bars:
            b_dt = parse_ist_datetime(bar.bar_ts_ist)
            if b_dt == target_dt:
                return bar.open
            if b_dt < target_dt and b_dt.date() == target_dt.date():
                latest_same_day_close = bar.close
            elif b_dt > target_dt:
                break
        return latest_same_day_close


class UpstoxBreezeLiveProvider:
    """Live HTTP adapter for Upstox Plus (/v2/expired-instruments/*) and Breeze 1s tie-breaker."""

    def __init__(
        self,
        *,
        upstox_access_token: str | None = None,
        breeze_session_token: str | None = None,
        breeze_api_key: str | None = None,
        upstox_base_url: str = "https://api.upstox.com",
        breeze_base_url: str = "https://api.icicidirect.com/breezeapi/api/v1",
        http_client: httpx.Client | None = None,
    ) -> None:
        self._upstox_token = (
            upstox_access_token
            if upstox_access_token is not None
            else os.environ.get("UPSTOX_ACCESS_TOKEN", "")
        )
        self._breeze_token = (
            breeze_session_token
            if breeze_session_token is not None
            else os.environ.get("BREEZE_SESSION_TOKEN", "")
        )
        self._breeze_api_key = (
            breeze_api_key
            if breeze_api_key is not None
            else os.environ.get("BREEZE_API_KEY", "")
        )
        self._upstox_base = upstox_base_url.rstrip("/")
        self._breeze_base = breeze_base_url.rstrip("/")
        self._client = http_client or httpx.Client(timeout=10.0)
        self._candle_cache: dict[tuple[str, str, str], list[MarketBar]] = {}

    def _upstox_headers(self) -> dict[str, str]:
        if not self._upstox_token:
            raise RuntimeError("UPSTOX_ACCESS_TOKEN is required for UpstoxBreezeLiveProvider")
        return {
            "Authorization": f"Bearer {self._upstox_token}",
            "Accept": "application/json",
        }

    def _resolve_expired_upstox_key(self, parts: list[str]) -> tuple[str, int | None]:
        prefix, underlying, expiry_str = parts[0], parts[1], parts[2]
        base_key = _UPSTOX_INDEX_BASE_KEY.get(underlying, f"NSE_EQ|{underlying}")
        is_opt = len(parts) == 5 and parts[4] in ("CE", "PE")
        endpoint = (
            "/v2/expired-instruments/option/contract"
            if is_opt
            else "/v2/expired-instruments/future/contract"
        )
        resp = self._client.get(
            f"{self._upstox_base}{endpoint}",
            params={"instrument_key": base_key, "expiry_date": expiry_str},
            headers=self._upstox_headers(),
        )
        resp.raise_for_status()
        payload: dict[str, Any] = resp.json()
        contracts = payload.get("data") or []
        if is_opt:
            strike_val = float(parts[3])
            right = parts[4]
            for item in contracts:
                if (
                    abs(float(item.get("strike_price", -1.0)) - strike_val) < 1e-4
                    and str(item.get("instrument_type", "")).upper() == right
                ):
                    lot = int(item["lot_size"]) if item.get("lot_size") else None
                    return str(item["instrument_key"]), lot
        elif contracts:
            lot = int(contracts[0]["lot_size"]) if contracts[0].get("lot_size") else None
            return str(contracts[0]["instrument_key"]), lot
        raise LookupError(f"Expired contract not found on Upstox for {'|'.join(parts)}")

    def _fetch_breeze_1s_prices(
        self, parts: list[str], bar_start_dt: datetime
    ) -> list[float] | None:
        if not (self._breeze_token and self._breeze_api_key) or parts[0] != "NSE_FO":
            return None
        from_s = bar_start_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        to_s = (bar_start_dt + timedelta(seconds=59)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        is_opt = len(parts) == 5 and parts[4] in ("CE", "PE")
        params: dict[str, Any] = {
            "interval": "1second",
            "from_date": from_s,
            "to_date": to_s,
            "stock_code": parts[1],
            "exchange_code": "NFO",
            "product_type": "options" if is_opt else "futures",
            "expiry_date": f"{parts[2]}T07:00:00.000Z",
        }
        if is_opt:
            params["strike_price"] = parts[3]
            params["right"] = "call" if parts[4] == "CE" else "put"
        resp = self._client.get(
            f"{self._breeze_base}/historicalcharts",
            params=params,
            headers={
                "X-SessionToken": self._breeze_token,
                "AppKey": self._breeze_api_key,
                "Accept": "application/json",
            },
        )
        if resp.status_code != 200:
            return None
        rows = resp.json().get("Success") or []
        prices = [float(r["close"]) for r in rows if "close" in r]
        return prices or None

    def get_candles(
        self,
        instrument_key: str,
        *,
        start_ts_ist: str | None = None,
        end_ts_ist: str | None = None,
        include_breeze_1s_tiebreaker: bool = False,
    ) -> list[MarketBar]:
        start_dt = (
            parse_ist_datetime(start_ts_ist)
            if start_ts_ist is not None
            else datetime(2026, 1, 1, 9, 15, tzinfo=IST_OFFSET)
        )
        end_dt = (
            parse_ist_datetime(end_ts_ist)
            if end_ts_ist is not None
            else datetime(2026, 4, 30, 15, 30, tzinfo=IST_OFFSET)
        )
        from_d = start_dt.date().isoformat()
        to_d = end_dt.date().isoformat()
        cache_key = (instrument_key, from_d, to_d)
        if cache_key in self._candle_cache and not include_breeze_1s_tiebreaker:
            return list(self._candle_cache[cache_key])

        parts = instrument_key.split("|")
        lot_size: int | None = None
        if len(parts) >= 4 and parts[0] in ("NSE_FO", "BSE_FO"):
            upstox_key, lot_size = self._resolve_expired_upstox_key(parts)
            encoded_key = quote(upstox_key, safe="")
            path = f"/v2/expired-instruments/historical-candle/{encoded_key}/1minute/{to_d}/{from_d}"
        else:
            encoded_key = quote(instrument_key, safe="")
            path = f"/v2/historical-candle/{encoded_key}/1minute/{to_d}/{from_d}"

        resp = self._client.get(f"{self._upstox_base}{path}", headers=self._upstox_headers())
        resp.raise_for_status()
        raw_candles: list[list[Any]] = (resp.json().get("data") or {}).get("candles") or []

        bars: list[MarketBar] = []
        for row in raw_candles:
            b_dt = parse_ist_datetime(str(row[0]))
            if b_dt < start_dt or b_dt > end_dt:
                continue
            one_sec = (
                self._fetch_breeze_1s_prices(parts, b_dt)
                if include_breeze_1s_tiebreaker and len(parts) >= 4
                else None
            )
            bars.append(
                MarketBar(
                    instrument_key=instrument_key,
                    bar_ts_ist=format_ist_iso(b_dt),
                    interval="1m",
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]) if len(row) > 5 and row[5] is not None else None,
                    open_interest=float(row[6]) if len(row) > 6 and row[6] is not None else None,
                    one_sec_prices=one_sec,
                    contract_expiry=parts[2] if len(parts) >= 4 else None,
                    lot_size=lot_size,
                )
            )
        bars.sort(key=lambda b: parse_ist_datetime(b.bar_ts_ist))
        self._candle_cache[cache_key] = bars
        return list(bars)

    def get_ltp_at_or_before(self, instrument_key: str, ts_ist: str) -> float | None:
        target_dt = parse_ist_datetime(ts_ist)
        day_start = format_ist_iso(target_dt.replace(hour=9, minute=15, second=0, microsecond=0))
        bars = self.get_candles(instrument_key, start_ts_ist=day_start, end_ts_ist=ts_ist)
        if not bars:
            return None
        last_bar = bars[-1]
        if parse_ist_datetime(last_bar.bar_ts_ist) == target_dt:
            return last_bar.open
        return last_bar.close


def create_market_provider(seeds_dir: str | Path | None = None) -> MarketCandleProvider:
    """Create environment-selected MarketCandleProvider (local fixture vs cloud Upstox/Breeze)."""
    if os.environ.get("TRUEPNL_ENV", "local").strip().lower() == "cloud":
        return UpstoxBreezeLiveProvider()
    return SeededFixtureCandleProvider(seeds_dir=seeds_dir)
