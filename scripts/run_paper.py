from alpha_bot.adapters.broker_paper import Order, PaperBroker
from alpha_bot.core.oco_core import OCOParams, build_oco
from alpha_bot.core.trailing_core import init_trailing, step


def main():
    broker = PaperBroker()
    entry, qty = 100.0, 1.0

    p = OCOParams(side="long", qty=qty, entry_price=entry,
                  take_profit_price=110.0, stop_loss_price=95.0)
    orders = build_oco(p)

    broker.place(Order(id=orders["tp"]["client_order_id"], side=orders["tp"]["side"],
                       type=orders["tp"]["type"], qty=qty, price=orders["tp"]["price"]))
    broker.place(Order(id=orders["sl"]["client_order_id"], side=orders["sl"]["side"],
                       type=orders["sl"]["type"], qty=qty, stop_price=orders["sl"]["stop_price"]))

    st = init_trailing(side="long", entry_price=entry, trail_pct=0.05)

    for px in [101, 102, 105, 108, 111]:
        st, trig = step(px, st)
        broker.tick(px)
        if trig:
            print(f"TRAILING activado @ {st.stop_price:.2f}")

    print("Fills:", [(f.order_id, f.price) for f in broker.fills()])

if __name__ == "__main__":
    main()
