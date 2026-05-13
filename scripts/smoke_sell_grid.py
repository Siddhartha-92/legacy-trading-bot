from __future__ import annotations
import os
import time
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

def main():
    os.environ.setdefault("ALPHA_ENV", "mock")
    os.environ.setdefault("HEADLESS", "1")
    symbol = os.getenv("SYMBOL", "LINKUSDT")
    qty = float(os.getenv("QTY", "0.05"))

    from alpha_bot.adapters import backend as be
    import state_manager as sm
    from order_manager import create_oco_wallet
    from trail_manager import update_trailing_stops

    p = be.get_price(symbol)
    logger.info(f"Grid base price={p}")

    below = [p - 0.01, p - 0.02, p - 0.03, p - 0.04]
    above = [p + 0.01, p + 0.02, p + 0.03, p + 0.04]
    trails = [0.1, 0.2, 0.3, 0.4]

    # SL común
    sl = p - 0.05

    # Crear 8 OCO Wallet
    for i, a in enumerate(below):
        create_oco_wallet(qty, trails[i], sl, a)
    for i, a in enumerate(above):
        create_oco_wallet(qty, trails[i], sl, a)

    # Loop corto: 40s
    start = time.time()
    armed = executed = 0
    while time.time() - start < 40:
        try:
            # Mock: oscilar un poco
            if os.getenv("ALPHA_ENV") == "mock":
                be.set_price(symbol, p + (0.02 if int(time.time()) % 2 == 0 else -0.02))
                sm.current_price = be.get_price(symbol)
                sm.last_tick_ts = time.time()
        except Exception:
            pass
        update_trailing_stops()
        # conteo
        st = [x.get("status") for x in sm.trailing_stops.values()]
        armed = st.count("armed")
        executed = st.count("executed")
        time.sleep(1)

    logger.info(f"Grid resumen: armed={armed}, executed={executed}")

if __name__ == "__main__":
    main()





