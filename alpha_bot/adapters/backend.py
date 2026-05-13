# alpha_bot/adapters/backend.py
"""
Backend adapter unificado para el bot de trailing.

SUPERFICIE PÚBLICA (API uniforme - NO MODIFICAR sin actualizar tests):
========================================================================

Funciones principales (OBLIGATORIAS en todos los backends):
  - get_price(symbol: str) -> float
  - place_limit_buy(symbol, price, qty, client_order_id=None) -> Dict
  - cancel_order(symbol, order_id=None, client_order_id=None) -> Dict
  - get_order(symbol, order_id=None, client_order_id=None) -> Dict
  - send_market_sell(symbol, qty, client_order_id=None) -> Dict
  - get_klines(symbol, interval, limit=100, start_ms=None, end_ms=None) -> List
  - get_account_balances() -> Dict[str, float]
  - get_key_fingerprint() -> str
  - get_symbol_filters(symbol=None) -> Dict

Funciones auxiliares:
  - get_open_orders(symbol=None)
  - get_account() -> Dict

Aliases legacy (compatibilidad):
  - get_link_price() - usa get_price con símbolo del config
  - send_limit_buy() - alias de place_limit_buy
  - create_limit_buy() - alias de place_limit_buy
  - set_price() - solo para paper/mock

BACKENDS SOPORTADOS:
  - paper    → alpha_bot.adapters.mock_paper
  - testnet  → alpha_bot.adapters.binance_testnet
  - live     → alpha_bot.adapters.binance_live

TESTS QUE VERIFICAN ESTA API:
  - tests/test_backend_exports.py
  - tests/test_trail_import.py
  - scripts/echo_backend_api.py

NO REMOVER NINGUNA FUNCIÓN DE __all__ SIN ACTUALIZAR TESTS.
========================================================================
"""
from __future__ import annotations

import inspect
import os
import importlib
from typing import Any, Dict, Optional

# ------------------------------------------------------------
# 0) Cargar el .env ANTES de detectar backend
#    (usa tu loader; si falla, ignora sin romper)
# ------------------------------------------------------------
def _bootstrap_env() -> None:
    try:
        # Este loader tuyo mete en os.environ lo de DOTENV_PATH (Keys_*.env)
        from alpha_bot.cfg.env import load_config as _load
        _load()
    except Exception:
        # fallback opcional: si hay python-dotenv, intentar cargar DOTENV_PATH
        try:
            from dotenv import load_dotenv  # type: ignore
            path = os.getenv("DOTENV_PATH") or ".env"
            load_dotenv(dotenv_path=path, override=False)
        except Exception:
            pass

_bootstrap_env()

# ------------------------------------------------------------
# 1) Resolución de backend a usar: paper | testnet | live
# ------------------------------------------------------------
def _detect_backend() -> str:
    env = (os.getenv("ALPHA_ENV") or "").strip().lower()
    if env in ("paper", "mock"):
        return "paper"
    if env == "testnet":
        return "testnet"
    if env == "live":
        return "live"
    if os.getenv("BINANCE_TESTNET", "0") == "1":
        return "testnet"
    return "live"

BACKEND: str = _detect_backend()

# Mapa módulo-implementación
_IMPL_MOD_BY_BACKEND = {
    "paper":   "alpha_bot.adapters.mock_paper",
    "testnet": "alpha_bot.adapters.binance_testnet",
    "live":    "alpha_bot.adapters.binance_live",
}

_MODNAME = _IMPL_MOD_BY_BACKEND.get(BACKEND, _IMPL_MOD_BY_BACKEND["live"])
_IMPL = importlib.import_module(_MODNAME)


def get_backend() -> Any:
    """Devuelve la implementación concreta seleccionada."""
    return _IMPL

# ------------------------------------------------------------
# 2) Utilidades comunes que usan la config
# ------------------------------------------------------------
def _symbol_from_config() -> str:
    # Import diferido para evitar ciclos
    from config import config
    return config["symbol"]

# ------------------------------------------------------------
# 3) API pública unificada (wrappers)
# ------------------------------------------------------------

def get_price(symbol: str) -> float:
    """Obtiene precio actual del símbolo."""
    if hasattr(_IMPL, "get_price"):
        return float(_IMPL.get_price(symbol))
    # Fallback: get_klines close price
    if hasattr(_IMPL, "get_klines"):
        ks = _IMPL.get_klines(symbol=symbol, interval="1m", limit=1)
        if ks:
            return float(ks[-1][4])
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_price ni get_klines.")


def get_link_price() -> float:
    """Alias legacy: obtiene precio del símbolo principal."""
    return get_price(_symbol_from_config())


def place_limit_buy(
    symbol: str,
    price: float,
    qty: float,
    client_order_id: Optional[str] = None
) -> Dict[str, Any]:
    """Coloca orden LIMIT BUY."""
    if hasattr(_IMPL, "send_limit_buy"):
        return _IMPL.send_limit_buy(
            symbol=symbol,
            quantity=qty,
            price=price,
            client_order_id=client_order_id
        )
    if hasattr(_IMPL, "place_limit_buy"):
        return _IMPL.place_limit_buy(
            symbol=symbol,
            price=price,
            qty=qty,
            client_order_id=client_order_id
        )
    raise RuntimeError(f"Adapter {_MODNAME} no implementa place_limit_buy/send_limit_buy.")


def cancel_order(
    symbol: str,
    order_id: Optional[int | str] = None,
    client_order_id: Optional[str] = None
) -> Dict[str, Any]:
    """Cancela una orden por orderId o clientOrderId."""
    if hasattr(_IMPL, "cancel_order"):
        return _IMPL.cancel_order(
            symbol=symbol,
            order_id=order_id,
            client_order_id=client_order_id
        )
    raise RuntimeError(f"Adapter {_MODNAME} no implementa cancel_order.")


def get_order(
    symbol: str,
    order_id: Optional[int | str] = None,
    client_order_id: Optional[str] = None
) -> Dict[str, Any]:
    """Obtiene el estado de una orden."""
    if hasattr(_IMPL, "get_order"):
        return _IMPL.get_order(
            symbol=symbol,
            order_id=order_id,
            client_order_id=client_order_id
        )
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_order.")


def send_market_sell(
    symbol: str,
    qty: float,
    client_order_id: Optional[str] = None
) -> Dict[str, Any]:
    """Envía orden MARKET SELL."""
    if hasattr(_IMPL, "send_market_sell"):
        return _IMPL.send_market_sell(
            symbol=symbol,
            quantity=qty,
            client_order_id=client_order_id
        )
    raise RuntimeError(f"Adapter {_MODNAME} no implementa send_market_sell.")


def get_klines(
    symbol: str,
    interval: str,
    limit: int = 100,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None
):
    """Obtiene velas/klines históricas."""
    if hasattr(_IMPL, "get_klines"):
        return _IMPL.get_klines(
            symbol=symbol,
            interval=interval,
            limit=limit,
            start_ms=start_ms,
            end_ms=end_ms
        )
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_klines.")


def get_account_balances() -> Dict[str, float]:
    """Obtiene balances de cuenta (solo assets con free > 0)."""
    if hasattr(_IMPL, "get_account_balances"):
        return _IMPL.get_account_balances()
    # Fallback: parsear desde get_account()
    if hasattr(_IMPL, "get_account"):
        acct = _IMPL.get_account()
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
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_account_balances ni get_account.")


def get_key_fingerprint() -> str:
    """Obtiene un fingerprint de la API key activa (últimos 6 chars)."""
    if hasattr(_IMPL, "get_key_fingerprint"):
        return _IMPL.get_key_fingerprint()
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_key_fingerprint.")


def get_symbol_filters(symbol: Optional[str] = None) -> Dict[str, Any]:
    """Obtiene filtros de trading del símbolo."""
    sym = symbol or _symbol_from_config()
    if hasattr(_IMPL, "get_symbol_filters"):
        return _IMPL.get_symbol_filters(sym)
    if hasattr(_IMPL, "get_exchange_info"):
        info = _IMPL.get_exchange_info(sym)
        filters = {f["filterType"]: f for f in info.get("filters", [])}
        price = filters.get("PRICE_FILTER", {})
        lot   = filters.get("LOT_SIZE", {})
        min_not = filters.get("MIN_NOTIONAL", {})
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
            "minNotional": {k: v for k, v in (min_not or {}).items()},
        }
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_symbol_filters/get_exchange_info.")


def get_open_orders(symbol: Optional[str] = None):
    """Obtiene órdenes abiertas (opcional)."""
    if hasattr(_IMPL, "get_open_orders"):
        return _IMPL.get_open_orders(symbol=symbol) if symbol else _IMPL.get_open_orders()
    return []


def get_account() -> Dict[str, Any]:
    """Obtiene info completa de cuenta."""
    if hasattr(_IMPL, "get_account"):
        return _IMPL.get_account()
    raise RuntimeError(f"Adapter {_MODNAME} no implementa get_account.")


# ────────────────────────────────────────────────────────────────────
# Aliases de compatibilidad con código legacy
# ────────────────────────────────────────────────────────────────────

def send_limit_buy(symbol: str, quantity: float, price: float, client_order_id: Optional[str] = None):
    """Alias legacy: usar place_limit_buy en código nuevo."""
    return place_limit_buy(symbol, price, quantity, client_order_id)


def create_limit_buy(symbol: str, price: float, quantity: float, client_order_id: Optional[str] = None):
    """Alias legacy: usar place_limit_buy en código nuevo."""
    return place_limit_buy(symbol, price, quantity, client_order_id)


# Paper-only
def set_price(price: float, symbol: Optional[str] = None):
    """
    Wrapper tolerante:
    - Preferimos impl.set_price(price)
    - Si el impl pide (symbol, price), lo detectamos y reenviamos.
    """
    impl = get_backend()
    fn = getattr(impl, "set_price", None)
    if fn is None:
        raise AttributeError("El backend actual no expone set_price")

    price = float(price)
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        sig = None

    if sig is not None:
        params = list(sig.parameters.values())
        if len(params) == 1:
            return fn(price)
        if len(params) >= 2:
            sym = symbol
            if not sym:
                sym = getattr(impl, "symbol", None) or os.environ.get("SYMBOL")
            if not sym:
                try:
                    sym = _symbol_from_config()
                except Exception:
                    sym = "BTCUSDT"
            return fn(sym, price)

    try:
        return fn(price)
    except TypeError:
        sym = symbol
        if not sym:
            sym = getattr(impl, "symbol", None) or os.environ.get("SYMBOL")
        if not sym:
            try:
                sym = _symbol_from_config()
            except Exception:
                sym = "BTCUSDT"
        return fn(sym, price)

    raise TypeError("set_price del backend no acepta (price) ni (symbol, price)")


# ────────────────────────────────────────────────────────────────────
# Exports públicos
# ────────────────────────────────────────────────────────────────────

__all__ = [
    # Metadata
    "BACKEND",
    # API principal
    "get_price",
    "place_limit_buy",
    "cancel_order",
    "get_order",
    "send_market_sell",
    "get_klines",
    "get_account_balances",
    "get_key_fingerprint",
    "get_symbol_filters",
    "get_open_orders",
    "get_account",
    # Aliases legacy
    "get_link_price",
    "send_limit_buy",
    "create_limit_buy",
    "set_price",
]
