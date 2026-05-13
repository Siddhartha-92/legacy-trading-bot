from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional


# Estado global mínimo del simulador
_lock = threading.RLock()
_next_order_id = 1

# precios por símbolo ("SPOT")
_prices: Dict[str, float] = {}

# órdenes por orderId
_orders: Dict[int, Dict[str, Any]] = {}

# balances simples estilo Binance
_balances: Dict[str, Dict[str, float]] = {
    "USDT": {"free": 10_000.0, "locked": 0.0},
    "LINK": {"free": 0.0, "locked": 0.0},
    "BNB": {"free": 0.0, "locked": 0.0},
}


def _symbol_key(symbol: Optional[str]) -> str:
    s = (symbol or "LINKUSDT").upper()
    return s


def _now_ms() -> int:
    return int(time.time() * 1000)


def _ensure_price(symbol: str) -> float:
    # Si no hay precio seteado, inicializar con un valor razonable
    with _lock:
        if symbol not in _prices:
            # Valor por defecto si nadie llamó set_price aún
            _prices[symbol] = 10.0
        return float(_prices[symbol])


def _allocate_order_id() -> int:
    global _next_order_id
    with _lock:
        oid = _next_order_id
        _next_order_id += 1
        return oid


def _make_order_dict(
    *,
    order_id: int,
    symbol: str,
    side: str,
    price: float,
    qty: float,
    status: str,
) -> Dict[str, Any]:
    return {
        "orderId": order_id,
        "symbol": symbol,
        "price": f"{price:.8f}",
        "origQty": f"{qty:.8f}",
        "executedQty": f"{qty:.8f}" if status == "FILLED" else f"{0.0:.8f}",
        "status": status,
        "type": "LIMIT",
        "side": side.upper(),
        "timeInForce": "GTC",
        "transactTime": _now_ms(),
    }


def reset_state(usdt: float = 10_000.0, link: float = 0.0) -> None:
    """Resetea balances, órdenes y precios a un baseline predecible."""
    global _next_order_id
    with _lock:
        _balances["USDT"]["free"] = float(usdt)
        _balances["USDT"]["locked"] = 0.0
        _balances["LINK"]["free"] = float(link)
        _balances["LINK"]["locked"] = 0.0
        _orders.clear()
        _prices.clear()
        _next_order_id = 1


def set_price(symbol: str, price: float) -> None:
    s = _symbol_key(symbol)
    p = float(price)
    with _lock:
        _prices[s] = p

        # Intentar rellenar órdenes abiertas a precio de mercado
        # BUY se llena si market <= limit; (si agregáramos SELL: market >= limit)
        for o in list(_orders.values()):
            if (o.get("symbol") or "") != s:
                continue
            if (o.get("status") or "").upper() != "NEW":
                continue
            side = (o.get("side") or "").upper()
            limit_price = float(o.get("price") or 0.0)
            limit_price = float(limit_price)  # ya es string con formato
            limit_price = float(o["price"]) if isinstance(o["price"], (int, float)) else float(o["price"])  # type: ignore

            qty = float(o.get("origQty") or 0.0)
            qty = float(qty) if isinstance(o.get("origQty"), (int, float)) else float(o.get("origQty", 0.0))

            if side == "BUY" and p <= limit_price:
                _fill_order_locked(o, exec_price=p, qty=qty)


def get_price(symbol: str) -> float:
    return _ensure_price(_symbol_key(symbol))


def get_klines(
    symbol: str,
    interval: str = "1m",
    limit: int = 100,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None
) -> List[List[Any]]:
    """
    Genera velas sintéticas planas al precio spot actual.
    
    Args:
        symbol: Par de trading (ej: LINKUSDT)
        interval: Intervalo temporal (1m, 3m, 5m, 15m, 1h, etc)
        limit: Número de velas (default 100)
        start_ms: Timestamp inicio en milisegundos (opcional, ignorado en mock)
        end_ms: Timestamp fin en milisegundos (opcional, ignorado en mock)
    
    Returns:
        Lista de velas formato Binance:
        [openTime, open, high, low, close, volume, closeTime, ...]
    """
    s = _symbol_key(symbol)
    price = _ensure_price(s)
    
    # Parsear intervalo para calcular duración en ms
    interval_ms = 60_000  # 1m por defecto
    if interval.endswith("m"):
        interval_ms = int(interval[:-1]) * 60_000
    elif interval.endswith("h"):
        interval_ms = int(interval[:-1]) * 60 * 60_000
    elif interval.endswith("d"):
        interval_ms = int(interval[:-1]) * 24 * 60 * 60_000
    
    now = _now_ms()
    out: List[List[Any]] = []
    # Formato estilo Binance: [openTime, open, high, low, close, volume, closeTime, ...]
    for i in range(int(limit)):
        open_t = now - (limit - i) * interval_ms
        close_t = open_t + interval_ms
        candle = [
            open_t,
            f"{price:.8f}",
            f"{price:.8f}",
            f"{price:.8f}",
            f"{price:.8f}",
            f"{0.0:.8f}",
            close_t,
            f"{0.0:.8f}",
            f"{0.0:.8f}",
            f"{0.0:.8f}",
            f"{0.0:.8f}",
        ]
        out.append(candle)
    return out


def _lock_funds_for_buy(usdt_cost: float) -> None:
    # Para el simulador, no diferenciamos free/locked salvo para consistencia
    _balances["USDT"]["free"] -= usdt_cost
    _balances["USDT"]["locked"] += usdt_cost


def _unlock_funds_for_buy(usdt_cost: float) -> None:
    _balances["USDT"]["locked"] -= usdt_cost
    _balances["USDT"]["free"] += usdt_cost


def _apply_fill_buy(exec_price: float, qty: float, usdt_cost_locked: float) -> None:
    # Liberar USDT bloqueado y acreditar LINK
    _balances["USDT"]["locked"] -= usdt_cost_locked
    # Consideramos que la ejecución consume el USDT bloqueado (fee 0 por simplicidad)
    spent = exec_price * qty
    # Si por redondeo quedó diferencia vs locked, ajustamos sobre free
    delta = usdt_cost_locked - spent
    _balances["USDT"]["free"] += max(0.0, delta)
    _balances["LINK"]["free"] += qty


def _fill_order_locked(order: Dict[str, Any], exec_price: float, qty: float) -> None:
    # Precondición: llamado bajo _lock
    order["status"] = "FILLED"
    order["executedQty"] = f"{qty:.8f}"
    order["price"] = f"{exec_price:.8f}"
    usdt_cost_locked = float(order.get("_usdt_cost_locked", exec_price * qty))
    _apply_fill_buy(exec_price=exec_price, qty=qty, usdt_cost_locked=usdt_cost_locked)


def send_limit_buy(symbol: str, quantity: float | str, price: float | str, client_order_id: Optional[str] = None) -> Dict[str, Any]:
    s = _symbol_key(symbol)
    qty = float(quantity)
    limit = float(price)

    with _lock:
        current = _ensure_price(s)
        oid = _allocate_order_id()

        status = "FILLED" if current <= limit else "NEW"
        od = _make_order_dict(order_id=oid, symbol=s, side="BUY", price=limit, qty=qty, status=status)
        if client_order_id:
            od["clientOrderId"] = client_order_id

        # Bloquear USDT al crear la OC
        usdt_cost = limit * qty
        _lock_funds_for_buy(usdt_cost)
        od["_usdt_cost_locked"] = usdt_cost  # metadato interno para revertir/cerrar

        if status == "FILLED":
            _apply_fill_buy(exec_price=current, qty=qty, usdt_cost_locked=usdt_cost)

        _orders[oid] = od
        return dict(od)


def send_market_sell(symbol: str, quantity: float | str) -> Dict[str, Any]:
    """Simula una venta a mercado: descuenta LINK y suma USDT al precio actual."""
    s = _symbol_key(symbol)
    qty = float(quantity)
    with _lock:
        price = _ensure_price(s)
        # Descuenta LINK (free si alcanza; si no, locked)
        free_link = _balances["LINK"]["free"]
        take = min(free_link, qty)
        _balances["LINK"]["free"] -= take
        rem = qty - take
        if rem > 0:
            _balances["LINK"]["locked"] = max(0.0, _balances["LINK"]["locked"] - rem)
        # Suma USDT
        _balances["USDT"]["free"] += price * qty
        return {
            "symbol": s,
            "status": "FILLED",
            "fills": [{"price": f"{price:.8f}", "qty": f"{qty:.8f}"}],
        }


def cancel_order(
    symbol: str,
    order_id: Optional[int | str] = None,
    client_order_id: Optional[str] = None
) -> Dict[str, Any]:
    """Cancela una orden por orderId o clientOrderId."""
    # En el mock solo usamos orderId por simplicidad
    if order_id is None:
        # Buscar por clientOrderId si no hay orderId
        if client_order_id:
            with _lock:
                for oid, od in _orders.items():
                    if od.get("clientOrderId") == client_order_id:
                        order_id = oid
                        break
        if order_id is None:
            return {"status": "UNKNOWN", "msg": "Order not found"}
    
    oid = int(order_id)
    with _lock:
        od = _orders.get(oid)
        if not od:
            return {"orderId": oid, "status": "UNKNOWN"}
        if (od.get("status") or "").upper() != "NEW":
            return dict(od)
        # Devolver fondos
        usdt_cost = float(od.get("_usdt_cost_locked", 0.0))
        _unlock_funds_for_buy(usdt_cost)
        od["status"] = "CANCELED"
        return dict(od)


def get_order(
    symbol: str,
    order_id: Optional[int | str] = None,
    client_order_id: Optional[str] = None
) -> Dict[str, Any]:
    """Obtiene estado de una orden por orderId o clientOrderId."""
    # En el mock solo usamos orderId por simplicidad
    if order_id is None:
        # Buscar por clientOrderId si no hay orderId
        if client_order_id:
            with _lock:
                for oid, od in _orders.items():
                    if od.get("clientOrderId") == client_order_id:
                        order_id = oid
                        break
        if order_id is None:
            return {"status": "UNKNOWN", "msg": "Order not found"}
    
    oid = int(order_id)
    with _lock:
        od = _orders.get(oid)
        if od:
            return dict(od)
    # Si no existe, devolver un stub con estado UNKNOWN
    return {"orderId": oid, "symbol": _symbol_key(symbol), "status": "UNKNOWN"}


def get_open_orders(symbol: Optional[str] = None) -> List[Dict[str, Any]]:
    s = _symbol_key(symbol) if symbol else None
    with _lock:
        out = []
        for od in _orders.values():
            if (od.get("status") or "").upper() != "NEW":
                continue
            if s and (od.get("symbol") or "") != s:
                continue
            out.append(dict(od))
        return out


def get_account() -> Dict[str, Any]:
    with _lock:
        balances = [
            {"asset": a, "free": f"{v.get('free', 0.0):.8f}", "locked": f"{v.get('locked', 0.0):.8f}"}
            for a, v in _balances.items()
        ]
        return {"balances": balances, "updateTime": _now_ms()}


def get_account_balances() -> Dict[str, float]:
    """Expone balances free>0 del mock."""
    with _lock:
        out: Dict[str, float] = {}
        for a, v in _balances.items():
            free = float(v.get("free", 0.0))
            if free > 0:
                out[a] = free
        return out


def get_key_fingerprint() -> str:
    """Devuelve un fingerprint mock de la API key."""
    return "MOCK_K"


# Helpers opcionales para filtros (algunos callers los usan via backend)
def get_symbol_filters(symbol: str) -> Dict[str, Any]:
    # Filtros simples y permisivos; exponemos forma anidada y aplanada por compat
    nested = {
        "price": {"minPrice": 0.0, "maxPrice": 1e9, "tickSize": 0.01},
        "lot": {"minQty": 0.001, "maxQty": 1e9, "stepSize": 0.001},
        "minNotional": {"minNotional": 5.0},
    }
    # Aplanado para callers legacy que leen stepSize directamente
    flat = {
        "tickSize": nested["price"]["tickSize"],
        "stepSize": nested["lot"]["stepSize"],
        "minQty": nested["lot"]["minQty"],
        "maxQty": nested["lot"]["maxQty"],
        "minNotional": nested["minNotional"]["minNotional"],
    }
    return {**nested, **flat}


