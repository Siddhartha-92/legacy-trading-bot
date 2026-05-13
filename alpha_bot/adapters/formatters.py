from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
from typing import Tuple

from alpha_bot.adapters import backend as be


def _get_filters(symbol: str) -> dict:
    f = be.get_symbol_filters(symbol)
    # Normalizar accesos
    price = (f.get("price") or {})
    lot = (f.get("lot") or {})
    tick = price.get("tickSize") or f.get("tickSize") or 0.01
    step = lot.get("stepSize") or f.get("stepSize") or 0.01
    # minNotional puede venir anidado o plano
    min_not_field = f.get("minNotional")
    min_not: float
    if isinstance(min_not_field, dict):
        try:
            min_not = float(min_not_field.get("minNotional", 0.0) or 0.0)
        except Exception:
            min_not = 0.0
    elif isinstance(min_not_field, (int, float, str)):
        try:
            min_not = float(min_not_field)
        except Exception:
            min_not = 0.0
    else:
        min_not = 0.0
    return {"tickSize": float(tick), "stepSize": float(step), "minNotional": float(min_not)}


def quantize_price(symbol: str, price: float | str) -> float:
    filters = _get_filters(symbol)
    tick = Decimal(str(filters["tickSize"]))
    q = Decimal(str(price)).quantize(tick, rounding=ROUND_DOWN)
    return float(q)


def quantize_qty(symbol: str, qty: float | str) -> float:
    filters = _get_filters(symbol)
    step = Decimal(str(filters["stepSize"]))
    q = Decimal(str(qty)).quantize(step, rounding=ROUND_DOWN)
    return float(q)


def ensure_min_notional(symbol: str, price: float, qty: float) -> float:
    filters = _get_filters(symbol)
    min_notional = float(filters.get("minNotional") or 0.0)
    if min_notional <= 0:
        return float(qty)

    step = Decimal(str(filters["stepSize"]))
    p = Decimal(str(price))
    q = Decimal(str(qty))

    if p * q >= Decimal(str(min_notional)):
        return float(q)

    needed = Decimal(str(min_notional)) / p
    needed_q = needed.quantize(step, rounding=ROUND_DOWN)
    if needed_q > q:
        return float(needed_q)
    return float(q)


