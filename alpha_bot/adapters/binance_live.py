# alpha_bot/adapters/binance_live.py
# ───────────────────────────────────────────────────────────────────
# Adapter para Binance Spot Live (REST puro, sin python-binance)
# Lee config con alpha_bot.cfg.env.load_config() (respeta DOTENV_PATH).

from __future__ import annotations
import time
import hmac
import hashlib
import urllib.parse
import requests

# 1) Config (respeta DOTENV_PATH, e.g. DOTENV_PATH=Keys_live.env)
from alpha_bot.cfg.env import load_config
CFG = load_config()
IS_LIVE_CONFIG = (CFG.get("env") or "").lower() == "live"

BASE_URL = CFG.get("BINANCE_LIVE_BASE_URL") or "https://api.binance.com/api"
API_KEY  = (CFG.get("BINANCE_LIVE_API_KEY") or "").strip()
SECRET   = (CFG.get("BINANCE_LIVE_API_SECRET") or "").strip()
SIG_ALGO = (CFG.get("BINANCE_LIVE_SIG_ALGO") or "hmac").lower()

# 2) Helpers de firma / headers / timestamp
def _ts() -> int:
    return int(time.time() * 1000)

def _sign(params: dict) -> dict:
    if SIG_ALGO != "hmac":
        raise RuntimeError("Solo HMAC está soportado para live por ahora.")
    qs = urllib.parse.urlencode(params)
    sig = hmac.new(SECRET.encode(), qs.encode(), hashlib.sha256).hexdigest()
    params["signature"] = sig
    return params

def _headers() -> dict:
    return {"X-MBX-APIKEY": API_KEY}


def _ensure_live_ready() -> None:
    if not IS_LIVE_CONFIG:
        raise RuntimeError("Este adapter es SOLO para env=live")
    if not API_KEY or not SECRET:
        raise RuntimeError(
            "Faltan claves de live en la config. "
            "Asegurate de tener BINANCE_LIVE_API_KEY y BINANCE_LIVE_API_SECRET en tu Keys_live.env "
            "y de ejecutar con DOTENV_PATH=Keys_live.env"
        )

# 3) Endpoints mínimos que usa el bot (contratos esperados por backend.py)
def get_price(symbol: str) -> float:
    """
    Precio spot (ticker). Usado por backend.get_link_price().
    """
    _ensure_live_ready()
    r = requests.get(f"{BASE_URL}/v3/ticker/price", params={"symbol": symbol})
    r.raise_for_status()
    return float(r.json()["price"])

def get_klines(
    symbol: str,
    interval: str = "1m",
    limit: int = 100,
    start_ms: int | None = None,
    end_ms: int | None = None
):
    """
    Obtiene velas/klines del símbolo.
    
    Args:
        symbol: Par de trading (ej: LINKUSDT)
        interval: Intervalo temporal (1m, 3m, 5m, 15m, 1h, etc)
        limit: Número de velas (default 100)
        start_ms: Timestamp inicio en milisegundos (opcional)
        end_ms: Timestamp fin en milisegundos (opcional)
    
    Returns:
        Lista de velas formato Binance:
        [openTime, open, high, low, close, volume, closeTime, ...]
    """
    _ensure_live_ready()
    params = {"symbol": symbol, "interval": interval, "limit": int(limit)}
    if start_ms is not None:
        params["startTime"] = int(start_ms)
    if end_ms is not None:
        params["endTime"] = int(end_ms)
    r = requests.get(f"{BASE_URL}/v3/klines", params=params)
    r.raise_for_status()
    return r.json()

def get_account() -> dict:
    """
    Balances y account info (state_manager.update_wallet_from_binance).
    """
    _ensure_live_ready()
    params = {"timestamp": _ts()}
    params = _sign(params)
    r = requests.get(f"{BASE_URL}/v3/account", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()

def get_account_balances() -> dict[str, float]:
    _ensure_live_ready()
    acct = get_account()
    out: dict[str, float] = {}
    for b in acct.get("balances", []):
        try:
            asset = str(b.get("asset") or "").upper()
            free = float(b.get("free") or 0)
        except Exception:
            continue
        if free > 0:
            out[asset] = free
    return out

def get_open_orders(symbol: str | None = None):
    """
    Ordenes abiertas (opcional). Útil para depurar.
    """
    _ensure_live_ready()
    params = {"timestamp": _ts()}
    if symbol:
        params["symbol"] = symbol
    params = _sign(params)
    r = requests.get(f"{BASE_URL}/v3/openOrders", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()

def create_limit_buy(symbol: str, price: float, quantity: float, client_order_id: str | None = None) -> dict:
    """
    Crea una orden LIMIT BUY (contrato que te pedía console_interface).
    """
    _ensure_live_ready()
    params = {
        "symbol":     symbol,
        "side":       "BUY",
        "type":       "LIMIT",
        "timeInForce":"GTC",
        "price":      f"{float(price):.8f}",
        "quantity":   f"{float(quantity):.8f}",
        "timestamp":  _ts(),
    }
    if client_order_id:
        params["newClientOrderId"] = client_order_id
    params = _sign(params)
    r = requests.post(f"{BASE_URL}/v3/order", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()

def get_order(
    symbol: str,
    order_id: str | int | None = None,
    client_order_id: str | None = None
) -> dict:
    """
    Estado de una orden concreta (state_manager.sync_orders).
    Puede consultar por orderId o origClientOrderId.
    """
    _ensure_live_ready()
    params = {"symbol": symbol, "timestamp": _ts()}
    if order_id is not None:
        params["orderId"] = int(order_id)
    elif client_order_id is not None:
        params["origClientOrderId"] = client_order_id
    else:
        raise ValueError("Debe proporcionar order_id o client_order_id")
    
    params = _sign(params)
    r = requests.get(f"{BASE_URL}/v3/order", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()

def cancel_order(
    symbol: str,
    order_id: str | int | None = None,
    client_order_id: str | None = None
) -> dict:
    """
    Cancelar una orden por orderId o origClientOrderId.
    """
    _ensure_live_ready()
    params = {"symbol": symbol, "timestamp": _ts()}
    if order_id is not None:
        params["orderId"] = int(order_id)
    elif client_order_id is not None:
        params["origClientOrderId"] = client_order_id
    else:
        raise ValueError("Debe proporcionar order_id o client_order_id")
    
    params = _sign(params)
    r = requests.delete(f"{BASE_URL}/v3/order", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()

def get_symbol_filters(symbol: str) -> dict:
    """
    Devuelve los filtros de símbolo tal como los necesita order_manager:
    {
      "price": {"minPrice":..., "maxPrice":..., "tickSize":...},
      "lot":   {"minQty":...,  "maxQty":...,  "stepSize":...},
      "minNotional": {"minNotional": ...}
    }
    """
    _ensure_live_ready()
    r = requests.get(f"{BASE_URL}/v3/exchangeInfo", params={"symbol": symbol})
    r.raise_for_status()
    data = r.json()
    if not data or not data.get("symbols"):
        raise RuntimeError(f"exchangeInfo vacío para {symbol}")

    sym = data["symbols"][0]
    out = {
        "price": {},
        "lot": {},
        "minNotional": {},
    }
    for f in sym.get("filters", []):
        ftype = f.get("filterType")
        if ftype == "PRICE_FILTER":
            out["price"] = {
                "minPrice":   float(f.get("minPrice", 0) or 0),
                "maxPrice":   float(f.get("maxPrice", 0) or 0),
                "tickSize":   float(f.get("tickSize", 0) or 0),
            }
        elif ftype == "LOT_SIZE":
            out["lot"] = {
                "minQty":     float(f.get("minQty", 0) or 0),
                "maxQty":     float(f.get("maxQty", 0) or 0),
                "stepSize":   float(f.get("stepSize", 0) or 0),
            }
        elif ftype == "MIN_NOTIONAL":
            # en live a veces viene como string
            out["minNotional"] = {
                "minNotional": float(f.get("minNotional", 0) or 0)
            }
    return out

def send_market_sell(symbol: str, quantity: float, client_order_id: str | None = None) -> dict:
    """
    Orden MARKET SELL en Spot.
    """
    params = {
        "symbol":   symbol,
        "side":     "SELL",
        "type":     "MARKET",
        "quantity": f"{float(quantity):.8f}",
        "timestamp": _ts(),
    }
    if client_order_id:
        params["newClientOrderId"] = client_order_id
    params = _sign(params)
    r = requests.post(f"{BASE_URL}/v3/order", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()

def get_key_fingerprint() -> str:
    """Devuelve los últimos 6 caracteres de la API key de live."""
    if not API_KEY or len(API_KEY) < 6:
        return "NO_KEY"
    return API_KEY[-6:]
