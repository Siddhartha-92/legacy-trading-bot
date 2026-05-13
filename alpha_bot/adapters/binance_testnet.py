# alpha_bot/adapters/binance_testnet.py
from __future__ import annotations
import os
from typing import Any, Dict, List, Optional
from binance.client import Client

# === Lee claves de TESTNET desde env (Keys_testnet.env) ===
API_KEY = os.getenv("BINANCE_TESTNET_API_KEY", "")
API_SECRET = os.getenv("BINANCE_TESTNET_API_SECRET", "")
BASE_URL = os.getenv("BINANCE_TESTNET_BASE_URL", "https://testnet.binance.vision/api")

if not API_KEY or not API_SECRET:
    raise RuntimeError(
        "Faltan BINANCE_TESTNET_API_KEY / BINANCE_TESTNET_API_SECRET en el entorno."
        " Verificá Keys_testnet.env y que DOTENV_PATH apunte ahí."
    )

# Client oficial apuntado a TESTNET (firma+timestamp automáticos)
_client = Client(API_KEY, API_SECRET, testnet=True)
# Forzamos base url por compatibilidad de versiones:
try:
    _client.API_URL = BASE_URL
except Exception:
    pass

# --------- Helpers simples ----------
def _sym(symbol: Optional[str]) -> str:
    # Asegura string bien formateado si llega None
    return (symbol or os.getenv("SYMBOL") or "LINKUSDT").upper()

# --------- API esperada por backend.py ----------
def get_price(symbol: Optional[str] = None) -> float:
    s = _sym(symbol)
    data = _client.get_symbol_ticker(symbol=s)
    return float(data["price"])

def get_link_price() -> float:
    # Compat: usa el símbolo del config si backend lo pide como "link"
    return get_price(os.getenv("SYMBOL") or "LINKUSDT")

def get_klines(
    symbol: str,
    interval: str = "1m",
    limit: int = 100,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None
) -> List[List[Any]]:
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
    s = _sym(symbol)
    kwargs = {"symbol": s, "interval": interval, "limit": limit}
    if start_ms is not None:
        kwargs["startTime"] = int(start_ms)
    if end_ms is not None:
        kwargs["endTime"] = int(end_ms)
    return _client.get_klines(**kwargs)

def get_account() -> Dict[str, Any]:
    # Firma, timestamp y recvWindow los maneja la lib
    return _client.get_account()

def get_account_balances() -> Dict[str, float]:
    acct = get_account()
    out: Dict[str, float] = {}
    for b in acct.get("balances", []):
        try:
            asset = (b.get("asset") or "").upper()
            free = float(b.get("free") or 0)
        except Exception:
            continue
        if free > 0:
            out[asset] = free
    return out

def get_open_orders(symbol: Optional[str] = None):
    if symbol:
        return _client.get_open_orders(symbol=_sym(symbol))
    return _client.get_open_orders()

def get_order(
    symbol: str,
    order_id: Optional[int | str] = None,
    client_order_id: Optional[str] = None
):
    """Obtiene estado de una orden por orderId o clientOrderId."""
    kwargs = {"symbol": _sym(symbol)}
    if order_id is not None:
        kwargs["orderId"] = int(order_id)
    elif client_order_id is not None:
        kwargs["origClientOrderId"] = client_order_id
    else:
        raise ValueError("Debe proporcionar order_id o client_order_id")
    return _client.get_order(**kwargs)

def cancel_order(
    symbol: str,
    order_id: Optional[int | str] = None,
    client_order_id: Optional[str] = None
):
    """Cancela una orden por orderId o clientOrderId."""
    kwargs = {"symbol": _sym(symbol)}
    if order_id is not None:
        kwargs["orderId"] = int(order_id)
    elif client_order_id is not None:
        kwargs["origClientOrderId"] = client_order_id
    else:
        raise ValueError("Debe proporcionar order_id o client_order_id")
    return _client.cancel_order(**kwargs)

def send_limit_buy(symbol: str, quantity: float, price: float, client_order_id: str | None = None):
    # python-binance prefiere strings para qty/price
    kwargs = {
        "symbol": _sym(symbol),
        "quantity": str(quantity),
        "price": str(price),
    }
    if client_order_id:
        kwargs["newClientOrderId"] = client_order_id
    return _client.order_limit_buy(**kwargs)

# Alias legacy que tu backend expone
def order_limit_buy(symbol: str, quantity: float, price: float):
    return send_limit_buy(symbol, quantity, price)

def create_limit_buy(symbol: str, price: float, quantity: float):
    return send_limit_buy(symbol, quantity, price)

def get_exchange_info(symbol: Optional[str] = None):
    if symbol:
        return _client.get_symbol_info(_sym(symbol))
    return _client.get_exchange_info()

def get_symbol_filters(symbol: str) -> Dict[str, Any]:
    info = get_exchange_info(symbol)
    filters = {f["filterType"]: f for f in info.get("filters", [])}
    price = filters.get("PRICE_FILTER", {}) or {}
    lot   = filters.get("LOT_SIZE", {}) or {}
    min_not = filters.get("MIN_NOTIONAL", {}) or {}
    # Formato “normalizado” que espera tu backend
    return {
        "price": {
            "minPrice": float(price.get("minPrice", 0) or 0),
            "maxPrice": float(price.get("maxPrice", 0) or 0),
            "tickSize": float(price.get("tickSize", 0) or 0),
        },
        "lot": {
            "minQty": float(lot.get("minQty", 0) or 0),
            "maxQty": float(lot.get("maxQty", 0) or 0),
            "stepSize": float(lot.get("stepSize", 0) or 0),
        },
        "minNotional": dict(min_not),
    }

def send_market_sell(symbol: str, quantity: float, client_order_id: str | None = None):
    kwargs = {
        "symbol": _sym(symbol),
        "side": "SELL",
        "type": "MARKET",
        "quantity": str(quantity),
    }
    if client_order_id:
        kwargs["newClientOrderId"] = client_order_id
    return _client.create_order(**kwargs)

def get_key_fingerprint() -> str:
    """Devuelve los últimos 6 caracteres de la API key de testnet."""
    if not API_KEY or len(API_KEY) < 6:
        return "NO_KEY"
    return API_KEY[-6:]
