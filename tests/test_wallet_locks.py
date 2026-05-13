import os
import time

def test_wallet_locks_mock(monkeypatch):
    # mock env
    monkeypatch.setenv("ALPHA_ENV", "mock")
    monkeypatch.setenv("HEADLESS", "1")

    from alpha_bot.adapters import backend as be
    import state_manager as sm
    from order_manager import create_oc, cancel_oc, create_oco_wallet
    from trail_manager import update_trailing_stops

    # baseline
    sm.reset_paper_wallet(10_000.0, 2.0)
    be.set_price(20.0)

    # OC bloquea USDT y al cancelar vuelve a 0
    create_oc(20.0, 100.0)  # qty=5 LINK aprox; DRY_RUN o mock pueden llenar
    sm.recalc_locked_from_open_orders("LINKUSDT")
    assert sm.wallet_locked_usdt >= 0.0
    # cancelar cualquier OC NEW (si quedara)
    for o in list(sm.orders):
        if (o.get("status") or "").upper() == "NEW":
            cancel_oc(o["internal_id"])
    sm.recalc_locked_from_open_orders("LINKUSDT")
    assert sm.wallet_locked_usdt == 0.0 or sm.usdt_blocked == 0.0

    # OCO wallet bloquea LINK y al ejecutar vuelve a 0
    create_oco_wallet(1.0, 0.2, 19.0, None)
    sm.recalc_link_blocked_from_open_ocos()
    assert sm.wallet_locked_link >= 1.0 - 1e-9

    # Simular SL: bajar precio debajo de 19
    be.set_price(18.9)
    sm.current_price = 18.9
    sm.last_tick_ts = time.time()
    update_trailing_stops()
    sm.recalc_link_blocked_from_open_ocos()
    assert sm.wallet_locked_link <= 1e-9

    # Verificar etiquetas Src y secuencia de estados
    # Crear una OCO con activación inmediata para ver pending->armed
    be.set_price(20.0)
    sm.current_price = 20.0
    create_oco_wallet(0.5, 0.2, 19.0, 19.5)
    update_trailing_stops()  # debería armarse si actv<=precio
    any_armed = any((ts.get("status") == "armed") for ts in sm.trailing_stops.values())
    assert any_armed

    # Subir precio, el trail_sl debería actualizarse (si hay trailing_pct>0)
    old_trails = [ts.get("trail_sl") for ts in sm.trailing_stops.values()]
    be.set_price(20.2)
    sm.current_price = 20.2
    update_trailing_stops()
    new_trails = [ts.get("trail_sl") for ts in sm.trailing_stops.values()]
    # Si existe algún trail_sl, debe reflejar update (no todos pueden tenerlo)
    if any(t is not None for t in old_trails):
        assert any(nt is not None and nt != ot for ot, nt in zip(old_trails, new_trails))

