# scripts/smoke_live_trailing.py
import argparse
import time
from datetime import datetime, timezone

from binance.client import Client
from dotenv import load_dotenv

from alpha_bot.runtime.legacy_bridge import trailing_init, trailing_step

try:
    from alpha_bot.safety import assert_live_trade_allowed, LiveTradeBlocked
except Exception:  # pragma: no cover - fallback si módulo no está disponible
    assert_live_trade_allowed = None  # type: ignore
    LiveTradeBlocked = Exception  # type: ignore


def _guard_live(symbol: str, qty: float, px: float | None) -> bool:
    if assert_live_trade_allowed is None:
        print("WARN: módulo de seguridad no disponible; abortando orden real por seguridad.")
        return False

    last_px = px
    try:
        from price_manager import poll_once

        poll_once(symbol)
        import state_manager as _sm

        if _sm.current_price is not None:
            last_px = float(_sm.current_price)
    except Exception:
        pass

    notional = (last_px * qty) if (last_px is not None) else None
    try:
        assert_live_trade_allowed(symbol, qty, notional)
        return True
    except LiveTradeBlocked as e:  # type: ignore
        print(f"LIVE BLOCKED: {e}")
        return False


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Smoke de trailing live (solo lectura por defecto).")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--qty", type=float, default=0.001)
    parser.add_argument("--trail-pct", type=float, default=0.05)
    args = parser.parse_args(argv)

    load_dotenv("Keys.env")
    client = Client()

    symbol = args.symbol.upper()
    side = "long"
    trail_pct = float(args.trail_pct)
    qty = float(args.qty)

    ticker = float(client.get_symbol_ticker(symbol=symbol)["price"])
    st = trailing_init(side, ticker, trail_pct)

    print("time\t\t\tpx\tstop")
    for _ in range(60):
        px = float(client.get_symbol_ticker(symbol=symbol)["price"])
        st, trig = trailing_step(px, st)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"{now}\t{px:.4f}\t{st['stop_price']:.4f}")
        if trig:
            if _guard_live(symbol, qty, px):
                print(f"TRAIL HIT @ {px:.4f} (stop={st['stop_price']:.4f})")
                print("Live guard OK: aquí iría la orden real controlada.")
            return
        time.sleep(1)


if __name__ == "__main__":
    main()
