from __future__ import annotations
import argparse, time, os
from utils import make_client_order_id
from alpha_bot.safety import assert_live_trade_allowed, LiveTradeBlocked
from alpha_bot.adapters import backend as be
import state_manager as sm

def place_and_cancel(symbol: str, qty: float, limit_px: float, strategy: str="canary"):
    cid = make_client_order_id(strategy, symbol, "B")
    # create
    r = be.place_limit_buy(symbol, limit_px, qty, client_order_id=cid)
    # cancel
    try:
        be.cancel_order(symbol, client_order_id=cid)
    except Exception:
        pass
    return r

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default=os.environ.get("SYMBOL","BTCUSDT"))
    ap.add_argument("--qty", type=float, default=0.0001)
    ap.add_argument("--offset-pct", type=float, default=0.03, help="colocar muy lejos del mid: 3% por defecto")
    args = ap.parse_args()

    # Guard de live (bloquea si no está todo habilitado)
    try:
        # refrescar precio para notional y offset
        try:
            from price_manager import poll_once
            poll_once(args.symbol)
        except Exception:
            pass
        px = float(sm.current_price) if sm.current_price is not None else None
        if px is None:
            raise RuntimeError("No hay precio en cache; corré diag data --poll primero.")

        notional = px * args.qty
        assert_live_trade_allowed(args.symbol, args.qty, notional)

        # colocar LIMIT a "px*(1 - offset)" (buy por debajo del mercado → no ejecuta)
        limit_px = round(px * (1.0 - abs(args.offset_pct)), 2)
        r = place_and_cancel(args.symbol, args.qty, limit_px)
        print({"ok": True, "placed": True, "limit_px": limit_px, "cid": r.get("clientOrderId", "NA")})
    except LiveTradeBlocked as e:
        print({"ok": False, "blocked": True, "reason": str(e)})
    except Exception as e:
        print({"ok": False, "error": str(e)})

if __name__ == "__main__":
    main()

