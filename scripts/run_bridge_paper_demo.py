from alpha_bot.adapters.broker_paper import Order, PaperBroker
from alpha_bot.runtime.legacy_bridge import build_oco_from_prices, trailing_init, trailing_step


def main():
    broker = PaperBroker()
    side, entry, qty = "long", 100.0, 1.0
    tp, sl = 110.0, 95.0

    oco = build_oco_from_prices(side, qty, entry, tp, sl)
    broker.place(Order(id=oco["tp"]["client_order_id"], side=oco["tp"]["side"],
                       type=oco["tp"]["type"], qty=qty, price=oco["tp"]["price"]))
    broker.place(Order(id=oco["sl"]["client_order_id"], side=oco["sl"]["side"],
                       type=oco["sl"]["type"], qty=qty, stop_price=oco["sl"]["stop_price"]))

    st = trailing_init(side, entry, trail_pct=0.05)
    for px in [101, 105, 111, 109, 106, 104.4]:
        st, trig = trailing_step(px, st)
        broker.tick(px)
        if trig:
            print(f"TRAIL HIT @ {px:.2f} (stop={st['stop_price']:.2f})")

    print("Fills:", [(f.order_id, f.price) for f in broker.fills()])

if __name__ == "__main__":
    main()
