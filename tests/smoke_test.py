import os
import time


def _reset_local_state():
    import state_manager as sm
    with sm.state_lock:
        sm.orders.clear()
        sm.trailing_stops.clear()
        sm.pending_orders.clear()
        sm.pending_ocos.clear()
        sm.pending_balance_ocos.clear()
        sm.order_id_counter = 1
        # Reset wallet local (independiente del mock backend)
        sm.wallet_usdt = 10_000.0
        sm.wallet_locked_usdt = 0.0
        sm.wallet_link = 0.0
        sm.wallet_locked_link = 0.0
    sm.save_state()


def test_mock_full_flow_sl():
    # Asegurar backend mock
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters import backend as be
    import order_manager as om
    import state_manager as sm
    from config import config

    symbol = config["symbol"]
    print(f"[setup] ALPHA_ENV={os.environ.get('ALPHA_ENV')} symbol={symbol}")

    _reset_local_state()

    # Precio base 10.0
    be.set_price(10.0)
    print("[price] spot=10.0")

    # Crear OC: limit >= spot → fill inmediato en mock
    limit = 10.05
    usdt_amount = 10.05
    print(f"[create_oc] limit={limit} usdt={usdt_amount}")
    om.create_oc(limit_price=limit, usdt_amount=usdt_amount)

    assert sm.orders, "No se registró la OC"
    oc = sm.orders[-1]
    print(f"[oc] internal_id={oc['internal_id']} status={oc['status']}")

    # Si por cualquier razón quedó NEW, sincronizamos contra el backend
    if (oc.get("status") or "").upper() != "FILLED":
        om.sync_orders()
        oc = sm.orders[-1]
    assert (oc.get("status") or "").upper() == "FILLED", "La OC no quedó FILLED"
    iid = int(oc["internal_id"])

    # Crear OCO (trailing) sobre la OC FILLED: SL fijo por debajo
    trailing_pct = 5.0
    fixed_sl = 9.50
    print(f"[create_oco_filled] iid={iid} trail%={trailing_pct} sl@{fixed_sl}")
    om.create_oco_filled(iid, trailing_pct, fixed_sl)

    # Confirmar OCO pendiente
    assert sm.trailing_stops, "No se creó la OCO"
    oco_id = sorted(sm.trailing_stops.keys())[-1]
    ts = sm.trailing_stops[oco_id]
    assert (ts.get("status") or "").lower() == "pending"
    print(f"[oco] created id={oco_id} status={ts['status']}")

    # Simular caída por debajo del SL fijo → debería ejecutar por SL
    be.set_price(9.40)
    print("[price] spot=9.40 (debajo SL)")
    from state_manager import tick_trailing
    tick_trailing(9.40)

    ts = sm.trailing_stops[oco_id]
    print(f"[oco] after tick status={ts['status']} executed_by={ts.get('executed_by')}")
    assert (ts.get("status") or "").lower() == "executed"
    assert (ts.get("executed_by") or "").upper() == "SL"


def test_mock_full_flow_trail_take_profit_like():
    # Asegurar backend mock
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters import backend as be
    import order_manager as om
    import state_manager as sm
    from config import config

    symbol = config["symbol"]
    print(f"[setup] ALPHA_ENV={os.environ.get('ALPHA_ENV')} symbol={symbol}")

    _reset_local_state()

    # Precio base 10.0
    be.set_price(10.0)
    print("[price] spot=10.0")

    # Crear OC: fill inmediato
    limit = 10.10
    usdt_amount = 10.10
    print(f"[create_oc] limit={limit} usdt={usdt_amount}")
    om.create_oc(limit_price=limit, usdt_amount=usdt_amount)
    assert sm.orders, "No se registró la OC"
    oc = sm.orders[-1]
    if (oc.get("status") or "").upper() != "FILLED":
        om.sync_orders()
        oc = sm.orders[-1]
    assert (oc.get("status") or "").upper() == "FILLED"
    iid = int(oc["internal_id"])

    # Crear OCO con trailing: subir precio para fijar un máximo y luego caer hasta SL dinámico
    trailing_pct = 10.0  # 10%
    fixed_sl = 9.0       # muy bajo, no debe activar el fijo
    print(f"[create_oco_filled] iid={iid} trail%={trailing_pct} sl@{fixed_sl}")
    om.create_oco_filled(iid, trailing_pct, fixed_sl)
    assert sm.trailing_stops, "No se creó la OCO"
    oco_id = sorted(sm.trailing_stops.keys())[-1]
    print(f"[oco] created id={oco_id}")

    # Subida de precio (simula TP al estilo trailing: sólo se ejecuta cuando cae al SL dinámico)
    be.set_price(12.00)
    print("[price] spot=12.00 (nuevo máximo)")
    from state_manager import tick_trailing
    tick_trailing(12.00)

    # Con 12.00 y trail 10%, el SL dinámico queda en 10.80
    be.set_price(10.75)
    print("[price] spot=10.75 (debajo de dyn SL ≈ 10.80)")
    tick_trailing(10.75)

    ts = sm.trailing_stops[oco_id]
    print(f"[oco] after trailing drop status={ts['status']} executed_by={ts.get('executed_by')}")
    assert (ts.get("status") or "").lower() == "executed"
    assert (ts.get("executed_by") or "").upper() == "TRAIL"





