from __future__ import annotations
import os
import time
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)


def main():
    os.environ.setdefault("ALPHA_ENV", "testnet")
    os.environ.setdefault("HEADLESS", "1")
    os.environ.setdefault("DRY_RUN", "1")
    os.environ.setdefault("USE_WS", "0")
    symbol = os.getenv("SYMBOL", "LINKUSDT")
    qty = float(os.getenv("QTY", "0.05"))

    from alpha_bot.adapters import backend as be
    import state_manager as sm
    from order_manager import create_oco_wallet
    from trail_manager import update_trailing_stops

    # fingerprint y balances
    try:
        from alpha_bot.adapters.backend import get_key_fingerprint, get_account_balances
        fp = get_key_fingerprint()
        logger.info(f"API fingerprint: {fp}")
        bals = get_account_balances()
        if bals:
            logger.info("Balances API (free>0):")
            for a, v in bals.items():
                logger.info(f"  {a}: {v}")
    except Exception as e:
        logger.warning(f"No se pudieron obtener fingerprint/balances: {e}")

    p = be.get_price(symbol)
    logger.info(f"[TESTNET DRY_RUN] Grid base price={p}")

    below = [p - 0.01, p - 0.02, p - 0.03, p - 0.04]
    above = [p + 0.01, p + 0.02, p + 0.03, p + 0.04]
    trails = [0.1, 0.2, 0.3, 0.4]
    sl = p - 0.05

    for i, a in enumerate(below):
        create_oco_wallet(qty, trails[i % len(trails)], sl, a)
    for i, a in enumerate(above):
        create_oco_wallet(qty, trails[i % len(trails)], sl, a)

    # Loop: 30s poll
    start = time.time()
    while time.time() - start < 30:
        try:
            # En DRY_RUN, no hay WS; sólo procesar FSM con precio actual
            sm.current_price = be.get_price(symbol)
            sm.last_tick_ts = time.time()
        except Exception:
            pass
        update_trailing_stops()
        time.sleep(1)

    # Resumen
    o = sm.trailing_stops
    hdr = f"{'ID':<4} {'Src':<10} {'St':<8} {'Trail':<5} {'SL':<7} {'Qty':<8} {'ExecBy':<10}"
    print(hdr)
    print("-" * len(hdr))
    for oid, ts in o.items():
        print(
            f"{oid:<4} {str(ts.get('source','')):<10} {str(ts.get('status','')):<8} "
            f"{float(ts.get('trailing_pct') or 0):<5.2f} {str(ts.get('fixed_sl') or 'N/A'):<7} "
            f"{float(ts.get('quantity') or 0):<8.4f} {str(ts.get('executed_by') or ''):<10}"
        )

    # Balance diff rápido
    try:
        from alpha_bot.adapters.backend import get_account_balances
        bals = get_account_balances()
        local = {"USDT": sm.wallet_usdt, "LINK": sm.wallet_link}
        mism = []
        for a in set(list(local.keys()) + list(bals.keys())):
            if abs(float(local.get(a,0.0)) - float(bals.get(a,0.0))) > 1e-8:
                mism.append(a)
        if mism:
            logger.info(f"BalanceDiff: MISMATCH en {', '.join(mism)}")
        else:
            logger.info("BalanceDiff: OK")
    except Exception as e:
        logger.warning(f"balance_diff rápido falló: {e}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())


