from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

# ------------------ Modelos de orden / fill (paper) ------------------

@dataclass
class Order:
    id: str
    side: str      # BUY | SELL
    type: str      # LIMIT | MARKET | STOP_MARKET
    qty: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    status: str = "NEW"

@dataclass
class Fill:
    order_id: str
    price: float
    qty: float

@dataclass
class PaperBroker:
    latency_ticks: int = 0
    _orders: Dict[str, Order] = field(default_factory=dict)
    _fills: List[Fill] = field(default_factory=list)

    def place(self, o: Order) -> str:
        assert o.id not in self._orders, "id ya existe"
        self._orders[o.id] = o
        return o.id

    def cancel(self, order_id: str) -> None:
        if order_id in self._orders and self._orders[order_id].status == "NEW":
            self._orders[order_id].status = "CANCELED"

    def tick(self, price: float) -> None:
        """Evalúa ejecuciones contra un precio puntual (helper)."""
        for o in list(self._orders.values()):
            if o.status != "NEW":
                continue
            if o.type == "LIMIT" and o.price is not None:
                if (o.side == "BUY" and price <= o.price) or (o.side == "SELL" and price >= o.price):
                    self._fill(o, price)
            elif o.type == "STOP_MARKET" and o.stop_price is not None:
                if (o.side == "BUY" and price >= o.stop_price) or (o.side == "SELL" and price <= o.stop_price):
                    self._fill(o, price)

    def _fill(self, o: Order, price: float) -> None:
        o.status = "FILLED"
        self._fills.append(Fill(order_id=o.id, price=float(price), qty=float(o.qty)))

    def fills(self) -> List[Fill]:
        return list(self._fills)

# ------------------ Estado del “exchange” de papel ------------------

_broker = PaperBroker()
_active: Dict[str, Order] = {}
_canceled: Set[str] = set()
_seq = 1  # IDs numéricos simples

# Precio PAPER (último precio conocido / seteado)
_last_price: float = 23.00  # valor por defecto de arranque

def set_price(p: float) -> None:
    """Permite setear el precio PAPER desde la consola (paper_set_price)."""
    global _last_price
    _last_price = float(p)

def _next_id() -> str:
    global _seq
    oid = str(_seq)
    _seq += 1
    return oid

def _reap_fills() -> None:
    for f in _broker.fills():
        _active.pop(f.order_id, None)

# ------------------ Lecturas (vía endpoint público de Binance) ------------------

def _public_client():
    """Cliente público (sin keys) para lecturas de mercado."""
    try:
        from binance.client import Client
        return Client(api_key=None, api_secret=None)
    except Exception:
        return None

def _apply_candle(high: float, low: float, close: float) -> None:
    """
    Aplica la vela al broker de papel.
    Orden de evaluación conservador para no “perder” SL:
    1) low  (para SL de venta / limits de compra)
    2) high (para limits de venta / SL de compra)
    3) close (cierre de la vela)
    """
    global _last_price
    # Primero “recolectamos” fills anteriores
    _reap_fills()
    # Secuencia de precios representativa dentro de la vela
    _broker.tick(float(low))
    _broker.tick(float(high))
    _broker.tick(float(close))
    # Actualizamos “último precio”
    _last_price = float(close)
    _reap_fills()

def get_klines(symbol: str, interval: str = "1m", limit: int = 1) -> list:
    """
    Devuelve velas reales desde el endpoint público (spot). No requiere API keys.
    Además, aplica la última vela al broker de papel para disparar fills coherentes con H/L/Close.
    """
    client = _public_client()
    now = int(time.time() * 1000)

    if client is None:
        # Fallback mínimo si no hay lib binance
        p = str(_last_price)
        k = [now, p, p, p, p, "0", now + 60_000]
        # Aplica “vela plana” al precio actual (no dispara nada nuevo)
        _apply_candle(_last_price, _last_price, _last_price)
        return [k]

    try:
        ks = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        if ks:
            # Estructura Binance: [ openTime, open, high, low, close, volume, closeTime, ... ]
            k = ks[-1]
            high = float(k[2])
            low  = float(k[3])
            close = float(k[4])
            _apply_candle(high=high, low=low, close=close)
        return ks
    except Exception:
        # Fallback minimalista si hay error de red
        p = str(_last_price)
        k = [now, p, p, p, p, "0", now + 60_000]
        _apply_candle(_last_price, _last_price, _last_price)
        return [k]

def get_link_price() -> float:
    """
    Mantenido por compatibilidad; típicamente el backend usa el close de get_klines().
    """
    ks = get_klines("LINKUSDT", "1m", 1) or []
    if ks:
        return float(ks[-1][4])
    return float(_last_price)

def get_account() -> dict:
    # Solo para UI; los saldos reales de PAPER los maneja state_manager
    return {
        "balances": [
            {"asset": "USDT", "free": "10000", "locked": "0"},
            {"asset": "LINK", "free": "0", "locked": "0"},
        ]
    }

def get_symbol_filters(symbol: str) -> dict:
    return {
        "stepSize": 0.001,
        "minQty": 0.001,
        "tickSize": 0.01,
        "minNotional": 5.0,
    }

def get_open_orders(symbol: str):
    """
    PAPER: devuelve órdenes NEW simuladas como si fueran 'open orders' del exchange.
    Formato compatible con lo que espera sync_orders().
    """
    out = []
    for o in list(_broker._orders.values()):
        if o.status == "NEW":
            out.append({
                "symbol": symbol,
                "orderId": o.id,
                "clientOrderId": o.id,
                "status": "NEW",
                "type": o.type,
                "side": o.side,
                "price": str(o.price) if o.price is not None else None,
                "origQty": str(o.qty),
                "executedQty": "0",
            })
    return out

# ------------------ Órdenes (paper) ------------------

def send_limit_buy(symbol: str, qty: float, price: float) -> dict:
    oid = _next_id()
    o = Order(id=oid, side="BUY", type="LIMIT", qty=float(qty), price=float(price))
    _broker.place(o)
    _active[o.id] = o
    return {"status": "NEW", "clientOrderId": oid, "orderId": oid}

def cancel_order(symbol: str, client_order_id: str) -> dict:
    _canceled.add(client_order_id)
    _active.pop(client_order_id, None)
    _broker.cancel(client_order_id)
    return {"status": "CANCELED", "clientOrderId": client_order_id}

def get_order(symbol: str, client_order_id: str) -> dict:
    """
    Estado de la orden en PAPER:
      - NEW       si está en _active
      - CANCELED  si está en _canceled
      - FILLED    si aparece en _broker.fills()
    Devuelve una estructura básica compatible con Binance.
    """
    # Si sigue activa
    o = _active.get(client_order_id)
    if o and o.status == "NEW":
        return {
            "symbol": symbol,
            "clientOrderId": client_order_id,
            "orderId": client_order_id,
            "status": "NEW",
            "type": o.type,
            "side": o.side,
            "price": str(o.price or 0),
            "executedQty": "0",
        }

    # Si la marcamos cancelada
    if client_order_id in _canceled:
        return {
            "symbol": symbol,
            "clientOrderId": client_order_id,
            "orderId": client_order_id,
            "status": "CANCELED",
            "type": "LIMIT",
            "side": "BUY",
            "price": "0",
            "executedQty": "0",
        }

    # ¿Se llenó? (buscamos en fills)
    fills = [f for f in _broker.fills() if f.order_id == client_order_id]
    if fills:
        # En este simulador cada orden se llena en 1 fill
        f = fills[-1]
        return {
            "symbol": symbol,
            "clientOrderId": client_order_id,
            "orderId": client_order_id,
            "status": "FILLED",
            "type": "LIMIT",
            "side": "BUY",
            "price": str(f.price),
            "executedQty": str(f.qty),
        }

    # Fallback: si no la vemos en ningún lado, tratamos como cancelada
    return {
        "symbol": symbol,
        "clientOrderId": client_order_id,
        "orderId": client_order_id,
        "status": "CANCELED",
        "type": "LIMIT",
        "side": "BUY",
        "price": "0",
        "executedQty": "0",
    }
