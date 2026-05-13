from alpha_bot.adapters.broker_paper import Order, PaperBroker
from order_manager import make_oco


def main():
    side, qty, entry = "long", 1.0, 100.0
    tp, sl = 110.0, 95.0

    # Usamos TU make_oco (que llama al bridge/core)
    oco = make_oco(side, qty, entry, tp, sl)

    broker = PaperBroker()
    tp_o, sl_o = oco["tp"], oco["sl"]

    # Mapeo directo al broker paper (NO toca exchange real)
    broker.place(Order(id=tp_o["client_order_id"], side=tp_o["side"],
                       type=tp_o["type"], qty=tp_o["qty"], price=tp_o["price"]))
    broker.place(Order(id=sl_o["client_order_id"], side=sl_o["side"],
                       type=sl_o["type"], qty=sl_o["qty"], stop_price=sl_o["stop_price"]))

    # Camino de precios simple: debería llenar el TP en 111
    for px in [101, 105, 111]:
        broker.tick(px)

    print("Fills:", [(f.order_id, f.price) for f in broker.fills()])

if __name__ == "__main__":
    main()
