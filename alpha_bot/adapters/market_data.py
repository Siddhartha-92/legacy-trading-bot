"""
Market Data Module: Fuente única para datos de mercado (solo lectura).

Provee funciones resilientes con soporte para mainnet/testnet y
fallbacks deterministas cuando no hay red disponible.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List

try:
    import requests
except Exception:  # pragma: no cover - requests opcional
    requests = None  # type: ignore

_DATA_SOURCE = os.environ.get("DATA_SOURCE", "mainnet").lower()
_TIMEOUT = float(os.environ.get("MD_HTTP_TIMEOUT", "3.0"))
_BASE_URL = "https://api.binance.com" if _DATA_SOURCE == "mainnet" else "https://testnet.binance.vision"

_price_cache: Dict[str, Dict[str, Any]] = {}
_book_cache: Dict[str, Dict[str, Any]] = {}
_kline_cache: Dict[str, Dict[str, Any]] = {}


def _request_json(path: str, params: Dict[str, Any] | None = None) -> Any:
    if not requests:
        raise RuntimeError("requests no disponible")
    url = f"{_BASE_URL}{path}"
    response = requests.get(url, params=params or {}, timeout=_TIMEOUT)
    response.raise_for_status()
    return response.json()


def _interval_to_ms(interval: str) -> int:
    try:
        unit = interval[-1]
        value = int(interval[:-1])
    except Exception:
        return 60_000
    if unit == "m":
        return value * 60_000
    if unit == "h":
        return value * 60 * 60_000
    if unit == "d":
        return value * 24 * 60 * 60_000
    return 60_000


def get_price(symbol: str) -> float:
    sym = symbol.upper()
    if requests:
        try:
            data = _request_json("/api/v3/ticker/price", {"symbol": sym})
            price = float(data["price"])
            _price_cache[sym] = {"price": price, "ts": time.time()}
            return price
        except Exception:
            pass
    cached = _price_cache.get(sym)
    if cached and time.time() - float(cached.get("ts", 0.0)) <= 6.0:
        return float(cached["price"])
    price = 100.0
    _price_cache[sym] = {"price": price, "ts": time.time()}
    return price


def get_book(symbol: str) -> Dict[str, float]:
    sym = symbol.upper()
    if requests:
        try:
            data = _request_json("/api/v3/ticker/bookTicker", {"symbol": sym})
            bid = float(data["bidPrice"])
            ask = float(data["askPrice"])
            _book_cache[sym] = {"bid": bid, "ask": ask, "ts": time.time()}
            return {"bid": bid, "ask": ask}
        except Exception:
            pass
    cached = _book_cache.get(sym)
    if cached and time.time() - float(cached.get("ts", 0.0)) <= 6.0:
        return {"bid": float(cached["bid"]), "ask": float(cached["ask"])}
    mid = float(get_price(sym))
    spread = max(mid * 0.0002, 0.01)
    bid = mid - spread / 2.0
    ask = mid + spread / 2.0
    _book_cache[sym] = {"bid": bid, "ask": ask, "ts": time.time()}
    return {"bid": bid, "ask": ask}


def get_book_ticker(symbol: str) -> Dict[str, Any]:
    book = get_book(symbol)
    sym = symbol.upper()
    return {
        "symbol": sym,
        "bidPrice": f"{book['bid']:.8f}",
        "askPrice": f"{book['ask']:.8f}",
    }


def get_klines(symbol: str, interval: str = "1m", limit: int = 5) -> List[List[Any]]:
    sym = symbol.upper()
    safe_limit = max(1, int(limit))
    if requests:
        try:
            data = _request_json(
                "/api/v3/klines",
                {"symbol": sym, "interval": interval, "limit": safe_limit},
            )
            if isinstance(data, list) and data:
                _kline_cache[sym] = {"payload": data, "ts": time.time()}
                return data
        except Exception:
            pass
    cached = _kline_cache.get(sym)
    if cached:
        return cached["payload"]
    mid = float(get_price(sym))
    interval_ms = _interval_to_ms(interval)
    now = int(time.time() * 1000)
    candles: List[List[Any]] = []
    for i in range(safe_limit):
        open_t = now - (safe_limit - i) * interval_ms
        close_t = open_t + interval_ms
        candle = [
            open_t,
            f"{mid:.8f}",
            f"{mid:.8f}",
            f"{mid:.8f}",
            f"{mid:.8f}",
            f"{0.0:.8f}",
            close_t,
            f"{0.0:.8f}",
            f"{0.0:.8f}",
            f"{0.0:.8f}",
            f"{0.0:.8f}",
        ]
        candles.append(candle)
    _kline_cache[sym] = {"payload": candles, "ts": time.time()}
    return candles


def get_data_source() -> str:
    return _DATA_SOURCE


