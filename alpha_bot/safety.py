from __future__ import annotations
import os
from typing import Optional


class LiveTradeBlocked(Exception):
    pass


def env_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return str(v).strip() in {"1", "true", "True", "YES", "yes"}


def get_env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except Exception:
        return float(default)


def assert_live_trade_allowed(symbol: str, qty: float, notional_usdt: Optional[float] = None) -> None:
    """
    Condiciones mínimas para habilitar una orden real:
    - ALPHA_ENV==live y DRY_RUN==0
    - LIVE_ALLOW_TRADE==1 explícito
    - MAX_ORDER_NOTIONAL_USDT respeta límites
    """
    alpha_env = os.environ.get("ALPHA_ENV", "paper").lower()
    dry_run = os.environ.get("DRY_RUN", "1")
    allow = env_bool("LIVE_ALLOW_TRADE", False)

    if alpha_env != "live":
        raise LiveTradeBlocked(f"Live trade bloqueado: ALPHA_ENV={alpha_env!r} (se requiere 'live').")
    if str(dry_run) != "0":
        raise LiveTradeBlocked("Live trade bloqueado: DRY_RUN!=0.")
    if not allow:
        raise LiveTradeBlocked("Live trade bloqueado: LIVE_ALLOW_TRADE!=1.")

    # Límite de notional (protección adicional)
    limit = get_env_float("MAX_ORDER_NOTIONAL_USDT", 100.0)
    if notional_usdt is not None and notional_usdt > limit:
        raise LiveTradeBlocked(
            f"Live trade bloqueado: notional {notional_usdt:.2f} > MAX_ORDER_NOTIONAL_USDT={limit:.2f}."
        )

