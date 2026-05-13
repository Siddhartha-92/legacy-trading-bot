import os
import sys


def smoke_fail(msg: str) -> None:
    print(f"SMOKE FAIL: {msg}")
    sys.exit(1)


def smoke_pass() -> None:
    print("SMOKE PASS")
    sys.exit(0)


def main() -> None:
    # 1) Forzar backend mock antes de cualquier import
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters import mock_paper as mock
    from alpha_bot.adapters import backend as be
    import state_manager as sm

    # 2) Reset estado mock y estado local
    print("[setup] reset mock state -> USDT=10000, LINK=0")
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

    # 3) Fijar precio base
    print("[price] set 20.00")
    be.set_price(20.00)

    # 4) Crear OC BUY 100 USDT @ 20.00
    qty = 100.0 / 20.0  # 5 LINK
    print("[OC] create buy 100 USDT @ 20.00 -> qty=5.0")
    # Usamos directamente el mock para evitar dependencias del order_manager
    resp = mock.send_limit_buy(symbol, quantity=qty, price=20.0)
    oid = resp.get("orderId")
    if not oid:
        smoke_fail("no se obtuvo orderId")
    info = mock.get_order(symbol, oid)
    print(f"[OC] status={info.get('status')}")
    if (info.get("status") or "").upper() != "FILLED":
        smoke_fail("OC no FILLED")

    # Wallet (mock) y wallet local deben reflejar 5 LINK
    acct = mock.get_account()
    link_free = next(float(b["free"]) for b in acct["balances"] if b["asset"] == "LINK")
    if link_free < 5.0 - 1e-9:
        smoke_fail("wallet LINK no refleja compra (mock)")
    # Sincronizar wallet local a partir de la cuenta mock
    sm.update_wallet_from_account(acct)

    # 5) OCO estilo fijo: TP=21.00, SL=19.00 sobre 5 LINK
    print("[OCO] fixed: qty=5, TP=21.00, SL=19.00")
    # Simular subida a 20.80 -> no ejecutar
    be.set_price(20.80)
    from state_manager import create_oco_wallet_internal, tick_trailing
    # Bloquear LINK y crear OCO (wallet)
    create_oco_wallet_internal(5.0, trailing_pct=0.0, fixed_sl=19.0, activation_price=None)
    # Tick con 20.80 (no debería ejecutar)
    tick_trailing(20.80)
    # Ahora bajar a 18.90 y tick -> debería ejecutar por SL
    be.set_price(18.90)
    tick_trailing(18.90)

    # Confirmar ejecución por SL
    with sm.state_lock:
        any_executed = False
        for ts in sm.trailing_stops.values():
            if (ts.get("status") or "").lower() == "executed":
                any_executed = True
                if (ts.get("executed_by") or "").upper() != "SL":
                    smoke_fail("OCO ejecutada pero no por SL")
        if not any_executed:
            smoke_fail("OCO no ejecutada tras bajar a SL")

    # 6) OCO con trailing: qty=5, trail_pct=2%
    print("[OCO] trailing: qty=5, trail_pct=2% desde entry 20.00")
    # Reset wallet y precio para una segunda prueba limpia
    mock.reset_state(10_000.0, 5.0)  # tener 5 LINK disponibles
    with sm.state_lock:
        sm.wallet_usdt = 10_000.0
        sm.wallet_link = 5.0
        sm.wallet_locked_link = 0.0
        sm.trailing_stops.clear()
    sm.save_state()
    be.set_price(20.00)
    create_oco_wallet_internal(5.0, trailing_pct=2.0, fixed_sl=19.0, activation_price=None)

    # Subir a 21.00 (highest=21), luego caer a 20.50 -> 2% trailing activa en ~20.58
    be.set_price(21.00)
    tick_trailing(21.00)
    be.set_price(20.50)
    tick_trailing(20.50)

    # Confirmar ejecución por TRAIL
    with sm.state_lock:
        any_executed = False
        for ts in sm.trailing_stops.values():
            if (ts.get("status") or "").lower() == "executed":
                any_executed = True
                if (ts.get("executed_by") or "").upper() != "TRAIL":
                    smoke_fail("OCO trailing ejecutada pero no por TRAIL")
        if not any_executed:
            smoke_fail("OCO trailing no ejecutada")

    smoke_pass()


if __name__ == "__main__":
    main()
