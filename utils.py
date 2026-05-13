# utils.py

from __future__ import annotations

import hashlib
import logging
import time
from typing import Optional


def fmt_float(val, decimals=2):
    try:
        return f"{float(val):.{decimals}f}"
    except Exception:
        return "N/A"


def current_timestamp():
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def log_info(msg: str):
    """Wrapper sobre logging.info + print opcional"""
    logging.info(msg)


def calculate_fill_info(fills):
    total_qty = sum(float(f["qty"]) for f in fills)
    total_value = sum(float(f["qty"]) * float(f["price"]) for f in fills)
    avg_price = total_value / total_qty if total_qty else 0.0
    return avg_price, total_value


def make_client_order_id(strategy: str, symbol: str, side: str, seed: Optional[str] = None) -> str:
    """
    Genera un clientOrderId determinístico y corto (<= 36 chars).
    Combina campos clave y un seed opcional.
    """
    base = f"{strategy}|{symbol}|{side}|{seed or ''}"
    h = hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]
    return f"{strategy[:6].upper()}_{symbol[:6].upper()}_{side[:1].upper()}_{h}"


def monotonic_suffix() -> str:
    """Sufijo corto para evitar colisiones si el exchange ya tiene el mismo ID."""
    return hex(int(time.time() * 1000))[-6:]
