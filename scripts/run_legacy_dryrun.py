# scripts/run_legacy_dryrun.py
from alpha_bot.adapters.broker_paper import Order, PaperBroker
from alpha_bot.runtime.legacy_bridge import trailing_init, trailing_step
from order_manager import make_oco


def main():
    # Parámetros de ejemplo (ajustables)
    side = "long"
    qty = 1.0
    entry = 100.0
    tp = 110.0
    sl = 95.0
    trail_pct = 0.05  # 5%

    # Crea órdenes OCO usando TU order_manager (wiring legacy → core)
    oco = make_oco(side, qty, entry, tp, sl)

    # Usa el broker de papel (no toca Binance)
    broker = PaperBroker()
    tp_o, sl_o = oco["tp"], oco["sl"]

    # Mapeo directo al broker de papel
    broker.place(Order(
        id=tp_o["client_order_id"], side=tp_o["side"],
        type=tp_o["type"], qty=tp_o["qty"], price=tp_o["price"]
    ))
    broker.place(Order(
        id=sl_o["client_order_id"], side=sl_o["side"],
        type=sl_o["type"], qty=sl_o["qty"], stop_price=sl_o["stop_price"]
    ))

    # Trailing “puro” del core a través del bridge
    st = trailing_init(side, entry, trail_pct)

    print("px\ttrail_stop\tfills")
    for px in [101.0, 105.0, 111.0, 109.0, 106.0, 104.4]:
        st, trig = trailing_step(px, st)
        broker.tick(px)
        fills = [(f.order_id, f.price) for f in broker.fills()]
        print(f"{px:.2f}\t{st['stop_price']:.2f}\t{fills}")
        if trig:
            print(f"TRAIL HIT @ {px:.2f} (stop={st['stop_price']:.2f})")

    print("Final fills:", [(f.order_id, f.price) for f in broker.fills()])

if __name__ == "__main__":
    main()
