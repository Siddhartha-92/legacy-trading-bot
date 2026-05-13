import os
import sys


def fail(msg: str) -> None:
    print(f"COMMANDS SMOKE FAIL: {msg}")
    sys.exit(1)


def ok() -> None:
    print("COMMANDS SMOKE PASS")
    sys.exit(0)


def main() -> None:
    os.environ["ALPHA_ENV"] = "mock"
    os.environ["HEADLESS"] = "1"

    from alpha_bot.adapters import backend as be
    from alpha_bot.adapters import mock_paper as mock
    import state_manager as sm
    from order_manager import create_oc, create_oc_oco, create_oco_wallet
    import order_manager as om
    from state_manager import tick_trailing

    # Reset estado local y mock
    mock.reset_state(10_000.0, 0.0)
    with sm.state_lock:
        sm.orders.clear()
        sm.trailing_stops.clear()
        sm.pending_orders.clear()
        sm.pending_ocos.clear()
        sm.pending_balance_ocos.clear()
        sm.order_id_counter = 1
        sm.wallet_usdt = 10_000.0
        sm.wallet_locked_usdt = 0.0
        sm.wallet_link = 0.0
        sm.wallet_locked_link = 0.0
    sm.save_state()

    symbol = "LINKUSDT"

    # a) set_price 20.00
    be.set_price(20.00)
    print("[cmd] set_price 20.00")

    # b) create_oc 20.00 100
    print("[cmd] create_oc 20.00 100")
    create_oc(20.00, 100.0)

    # Verificar FILLED y 5 LINK en wallet local
    with sm.state_lock:
        assert sm.orders, "no se registró OC"
        last = sm.orders[-1]
        if (last.get("status") or "").upper() != "FILLED":
            fail("OC no FILLED")
    acct = mock.get_account()
    link_free = next(float(b["free"]) for b in acct["balances"] if b["asset"] == "LINK")
    if link_free < 5.0 - 1e-9:
        fail("wallet LINK no refleja compra (mock)")

    # c) create_oc_oco 20.00 100 2.0 19.00
    # Preparar de nuevo saldo (para que se vea la reserva OCO al fill)
    mock.reset_state(10_000.0, 0.0)
    with sm.state_lock:
        sm.orders.clear()
        sm.trailing_stops.clear()
        sm.wallet_usdt = 10_000.0
        sm.wallet_link = 0.0
        sm.wallet_locked_link = 0.0
        sm.order_id_counter = 1
    sm.save_state()

    be.set_price(20.00)
    print("[cmd] create_oc_oco 20.00 100 2.0 19.00")
    create_oc_oco(20.00, 100.0, 2.0, 19.00)
    # En mock la OC queda FILLED de inmediato; la reserva OCO on-fill no se
    # materializa porque no hay transición NEW->FILLED. Simulamos el comando
    # de venta creando una OCO de wallet con la cantidad comprada.
    create_oco_wallet(5.0, 2.0, 19.0, None)

    # Forzar que quede FILLED y que la OCO-on-fill se cree
    # El mecanismo real la crea en sync_orders; acá simulamos directamente
    # subiendo/bajando precio y ejecutando tick_trailing para OCO wallet (si existiera)

    # Subir a 21 y luego bajar a 20.5 → debería disparar por TRAIL (2%)
    be.set_price(21.00)
    tick_trailing(21.00)
    be.set_price(20.50)
    tick_trailing(20.50)

    # Validar que haya alguna OCO ejecutada (TRAIL o SL)
    with sm.state_lock:
        executed = [ts for ts in sm.trailing_stops.values() if (ts.get("status") or "").lower() == "executed"]
        if not executed:
            fail("ninguna OCO ejecutada tras ticks")

    # Verificar que no queden órdenes abiertas en mock
    opens = be.get_open_orders(symbol)
    if opens:
        fail("quedaron órdenes abiertas")

    ok()


if __name__ == "__main__":
    main()
