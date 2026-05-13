"""
CLI mínima de diagnóstico:
  - diag data [--poll|-p]
  - diag book [SYMBOL]

Uso:
  python -m alpha_bot.commands diag data [--poll|-p]
  python -m alpha_bot.commands diag book BTCUSDT
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, Optional

# Cargar env antes de tocar adapters/config
try:
    from alpha_bot.bootstrap_env import load_env as _load_env
    _load_env()
except Exception:
    pass

import state_manager
from config import config
from alpha_bot.adapters import market_data as md
from alpha_bot.adapters import backend as be  # balances/fingerprint si aplica


def _json_print(obj: Dict[str, Any]) -> int:
    print(json.dumps(obj, sort_keys=True, ensure_ascii=False))
    return 0


def _diag_data(poll: bool = False) -> int:
    # Calentar cache si se pide
    if poll:
        try:
            from price_manager import poll_once
            poll_once()
        except Exception:
            pass

    px = state_manager.current_price
    ts = getattr(state_manager, "last_poll_ts", None)
    kl = getattr(state_manager, "last_klines", None) or []

    wallet = getattr(state_manager, "wallet_api", None)
    try:
        fp = be.get_key_fingerprint()
    except Exception:
        fp = None

    try:
        from price_manager import last_poll_error as lpe
    except Exception:
        lpe = None

    out = {
        "cache": {
            "symbol": config.get("symbol", "LINKUSDT"),
            "price": float(px) if px is not None else None,
            "last_poll_ts": float(ts) if ts is not None else None,
            "last_poll_age_s": (time.time() - ts) if ts else None,
            "klines_1m_last5": kl[-5:] if kl else [],
            "wallet_api": wallet or {},
            "key_fingerprint": fp,
        },
        "last_poll_error": lpe if lpe else None,
        "ok": px is not None and ts is not None,
    }
    return _json_print(out)


def _diag_book(symbol: Optional[str] = None) -> int:
    sym = (symbol or config.get("symbol") or "LINKUSDT").upper()
    try:
        if hasattr(md, "get_book"):
            book = md.get_book(sym)
            bid = float(book.get("bid"))
            ask = float(book.get("ask"))
            mid = (bid + ask) / 2.0
            return _json_print({"symbol": sym, "bid": bid, "ask": ask, "mid": mid})
        if hasattr(md, "get_price"):
            px = float(md.get_price(sym))
            spread = max(px * 0.0002, 0.01)
            bid = px - spread / 2.0
            ask = px + spread / 2.0
            mid = px
            return _json_print({"symbol": sym, "bid": bid, "ask": ask, "mid": mid, "derived": True})
        return _json_print({"symbol": sym, "error": "market_data.get_book/get_price no disponibles"})
    except Exception as e:
        return _json_print({"symbol": sym, "error": str(e)})


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in {"-h", "--help"}:
        print("Usage:\n  python -m alpha_bot.commands diag data [--poll|-p]\n  python -m alpha_bot.commands diag book [SYMBOL]")
        return 0

    if len(argv) >= 2 and argv[0] == "diag" and argv[1] == "data":
        # Permitir flag "--poll" opcional
        do_poll = ("--poll" in argv[2:]) or ("-p" in argv[2:])
        return _diag_data(poll=do_poll)

    if len(argv) >= 2 and argv[0] == "diag" and argv[1] == "book":
        sym = argv[2] if len(argv) >= 3 else None
        return _diag_book(sym)

    print(f"Unknown command: {' '.join(argv)}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

