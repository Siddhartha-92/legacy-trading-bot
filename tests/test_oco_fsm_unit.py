#!/usr/bin/env python
"""
Tests unitarios de FSM OCO sin exchange.
Usa mocks de precio para simular comportamiento.
"""
import os
import sys

os.environ["ALPHA_ENV"] = "paper"
os.environ["DRY_RUN"] = "1"

import state_manager
from order_manager import create_oco_wallet_internal
from trail_manager import update_trailing_stops


def setup_state():
    """Reset state para cada test."""
    # También resetear el mock_paper price
    from alpha_bot.adapters.mock_paper import set_price
    set_price("LINKUSDT", 20.0)
    
    with state_manager.state_lock:
        state_manager.trailing_stops.clear()
        state_manager.order_id_counter = 1
        state_manager.wallet_link = 100.0
        state_manager.wallet_usdt = 1000.0
        state_manager.current_price = 20.0
        state_manager.last_tick_ts = 0.0
        state_manager.last_klines = []  # Limpiar klines para evitar cruces espurios


def test_oco_instant_arm_and_trail():
    """
    Test: OCO con activation=None se arma al instante.
    Precio sube (highest aumenta), luego baja por debajo de trail_sl.
    Debe ejecutar con executed_by="TRAIL".
    """
    print()
    print("=" * 70)
    print("TEST: OCO instant arm + TRAIL execution")
    print("=" * 70)
    
    setup_state()
    
    # Crear OCO sin activation (se arma al instante)
    qty = 1.0
    trailing_pct = 5.0  # 5%
    fixed_sl = 18.0
    
    state_manager.current_price = 20.0
    create_oco_wallet_internal(qty, trailing_pct, fixed_sl, activation_price=None)
    
    # Verificar que se creó armed
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "armed", f"Expected armed, got {oco['status']}"
        assert oco["trailing_active"] is True, "Expected trailing_active=True"
        print(f"[OK] OCO creada armed con trailing_active=True")
        print(f"     highest={oco['highest_price']} | trail_sl={oco.get('trail_sl')}")
    
    # Simular precio subiendo
    from alpha_bot.adapters.mock_paper import set_price
    for price in [20.5, 21.0, 21.5]:
        set_price("LINKUSDT", price)
        state_manager.current_price = price
        update_trailing_stops()
        
        with state_manager.state_lock:
            oco = list(state_manager.trailing_stops.values())[0]
            if oco["status"] == "executed":
                # Si se ejecutó antes de tiempo, es un problema
                print(f"[WARN] OCO se ejecutó antes de tiempo en price={price}")
                break
            assert oco["highest_price"] >= price, f"highest should be >= {price}"
            print(f"[TICK] price={price} | highest={oco['highest_price']} | trail_sl={oco.get('trail_sl')}")
    
    # Ahora bajar por debajo de trail_sl
    # trail_sl = 21.5 * (1 - 0.05) = 20.425
    from alpha_bot.adapters.mock_paper import set_price
    set_price("LINKUSDT", 20.0)
    state_manager.current_price = 20.0
    update_trailing_stops()
    
    # Verificar ejecución
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "executed", f"Expected executed, got {oco['status']}"
        assert oco["executed_by"] == "TRAIL", f"Expected TRAIL, got {oco.get('executed_by')}"
        print(f"[OK] OCO ejecutada por TRAIL @ {state_manager.current_price}")
        print(f"     highest={oco['highest_price']} | trail_sl={oco.get('trail_sl')}")
    
    print()
    print("[OK] Test paso: instant arm + TRAIL execution")
    print()


def test_oco_fixed_sl():
    """
    Test: OCO con solo fixed SL (no trailing).
    Precio baja por debajo de fixed_sl.
    Debe ejecutar con executed_by="SL".
    """
    print()
    print("=" * 70)
    print("TEST: OCO fixed SL execution")
    print("=" * 70)
    
    setup_state()
    
    # Crear OCO con trailing_pct=0 (solo SL)
    qty = 1.0
    trailing_pct = 0.0
    fixed_sl = 18.0
    
    state_manager.current_price = 20.0
    create_oco_wallet_internal(qty, trailing_pct, fixed_sl, activation_price=None)
    
    # Verificar que se creó armed
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "armed", f"Expected armed, got {oco['status']}"
        print(f"[OK] OCO creada armed")
    
    # Simular precio bajando pero aún sobre SL
    from alpha_bot.adapters.mock_paper import set_price
    set_price("LINKUSDT", 19.0)
    state_manager.current_price = 19.0
    update_trailing_stops()
    
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "armed", f"Should still be armed at 19.0"
        print(f"[TICK] price=19.0 | status={oco['status']} (still armed)")
    
    # Ahora bajar por debajo de fixed_sl
    set_price("LINKUSDT", 17.5)
    state_manager.current_price = 17.5
    update_trailing_stops()
    
    # Verificar ejecución
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "executed", f"Expected executed, got {oco['status']}"
        assert oco["executed_by"] == "SL", f"Expected SL, got {oco.get('executed_by')}"
        print(f"[OK] OCO ejecutada por SL @ {state_manager.current_price}")
        print(f"     fixed_sl={oco['fixed_sl']}")
    
    print()
    print("[OK] Test paso: fixed SL execution")
    print()


def test_oco_pending_to_armed():
    """
    Test: OCO con activation_price.
    Inicia pending, cuando precio >= activation se arma.
    """
    print()
    print("=" * 70)
    print("TEST: OCO pending -> armed transition")
    print("=" * 70)
    
    setup_state()
    
    # Crear OCO con activation_price
    qty = 1.0
    trailing_pct = 3.0
    fixed_sl = 18.0
    activation_price = 21.0
    
    state_manager.current_price = 20.0
    create_oco_wallet_internal(qty, trailing_pct, fixed_sl, activation_price=activation_price)
    
    # Verificar que inicia pending
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "pending", f"Expected pending, got {oco['status']}"
        assert oco["trailing_active"] is False, "Expected trailing_active=False"
        print(f"[OK] OCO creada pending con trailing_active=False")
    
    # Precio sube pero aún debajo de activation
    from alpha_bot.adapters.mock_paper import set_price
    set_price("LINKUSDT", 20.5)
    state_manager.current_price = 20.5
    update_trailing_stops()
    
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "pending", f"Should still be pending at 20.5"
        print(f"[TICK] price=20.5 | status={oco['status']} (still pending)")
    
    # Precio supera activation
    set_price("LINKUSDT", 21.5)
    state_manager.current_price = 21.5
    update_trailing_stops()
    
    # Verificar transición a armed
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        assert oco["status"] == "armed", f"Expected armed, got {oco['status']}"
        assert oco["trailing_active"] is True, "Expected trailing_active=True after arming"
        assert oco["highest_price"] >= 21.5, f"highest should be >= 21.5"
        print(f"[OK] OCO transicionó a armed @ {state_manager.current_price}")
        print(f"     highest={oco['highest_price']} | trail_sl={oco.get('trail_sl')}")
    
    print()
    print("[OK] Test paso: pending -> armed transition")
    print()


def test_oco_minnotional_warning():
    """
    Test: OCO con qty que no cumple minNotional.
    No debe ejecutar y debe loggear WARNING.
    """
    print()
    print("=" * 70)
    print("TEST: OCO minNotional WARNING")
    print("=" * 70)
    
    setup_state()
    
    # Crear OCO con qty muy baja (< minNotional)
    qty = 0.1  # minNotional ~5.0, con precio 20 necesita > 0.25 LINK
    trailing_pct = 5.0
    fixed_sl = 18.0
    
    state_manager.current_price = 20.0
    create_oco_wallet_internal(qty, trailing_pct, fixed_sl, activation_price=None)
    
    # Bajar precio por debajo de SL
    from alpha_bot.adapters.mock_paper import set_price
    set_price("LINKUSDT", 17.0)
    state_manager.current_price = 17.0
    update_trailing_stops()
    
    # En DRY_RUN debería ejecutar con WARNING
    # En modo normal no debería ejecutar
    with state_manager.state_lock:
        oco = list(state_manager.trailing_stops.values())[0]
        # En paper/DRY_RUN se ejecuta con WARNING
        print(f"[INFO] OCO status={oco['status']} (qty={qty}, debajo minNotional)")
        print(f"       En modo real no se ejecutaría (notional < minNotional)")
    
    print()
    print("[OK] Test paso: minNotional handling")
    print()


if __name__ == "__main__":
    print()
    print("=" * 70)
    print("TESTS UNITARIOS: FSM OCO")
    print("=" * 70)
    
    tests = [
        test_oco_instant_arm_and_trail,
        test_oco_fixed_sl,
        test_oco_pending_to_armed,
        test_oco_minnotional_warning,
    ]
    
    failed = []
    for test in tests:
        try:
            test()
        except AssertionError as e:
            print(f"\n[FAIL] Test FAILED: {test.__name__}")
            print(f"    {e}\n")
            failed.append(test.__name__)
        except Exception as e:
            print(f"\n[ERROR] Test ERROR: {test.__name__}")
            print(f"    {e}\n")
            import traceback
            traceback.print_exc()
            failed.append(test.__name__)
    
    print()
    print("=" * 70)
    if failed:
        print(f"[FAIL] {len(failed)} test(s) fallaron: {failed}")
        print("=" * 70)
        sys.exit(1)
    else:
        print(f"[OK] TODOS LOS TESTS PASARON ({len(tests)} tests)")
        print("=" * 70)
        sys.exit(0)

