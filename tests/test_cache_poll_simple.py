#!/usr/bin/env python
"""
Test de cache poll simple: verifica que el polling cada 5s funciona.

Mock del backend que devuelve precio distinto cada llamada.
Verifica que:
1. Tras ~12s hubo >= 2 actualizaciones de state.current_price
2. status() solo lee del cache (no hay llamadas extra al backend)
"""
import os
import sys
import time
from unittest.mock import patch, MagicMock

os.environ["ALPHA_ENV"] = "paper"

import state_manager
from price_manager import start_data_poll_loop


def test_cache_poll_updates():
    """
    Verifica que el polling actualiza el cache cada ~5s.
    """
    print()
    print("=" * 70)
    print("TEST: Cache Poll Updates")
    print("=" * 70)
    
    call_count = [0]
    prices = [19.0, 19.5, 20.0, 20.5]
    
    def mock_get_price(symbol):
        """Mock que devuelve precio incremental."""
        price = prices[min(call_count[0], len(prices) - 1)]
        call_count[0] += 1
        return price
    
    def mock_get_klines(symbol, interval, limit=1, start_ms=None, end_ms=None):
        """Mock klines."""
        return [[0, "19.0", "20.0", "18.5", "19.5", "100", 0]]
    
    def mock_get_account_balances():
        """Mock balances."""
        return {"USDT": 1000.0, "LINK": 10.0}
    
    # Patch market_data y backend functions
    with patch('price_manager.md.get_price', side_effect=mock_get_price):
        with patch('price_manager.md.get_klines', side_effect=mock_get_klines):
            with patch('price_manager.be.get_account_balances', side_effect=mock_get_account_balances):
                # Iniciar polling
                start_data_poll_loop()
                
                # Esperar primera actualización
                time.sleep(1)
                first_price = state_manager.current_price
                print(f"[TICK 0] Precio inicial: {first_price}")
                
                # Esperar ~12s para tener >= 2 actualizaciones (poll cada 5s)
                time.sleep(12)
                
                final_price = state_manager.current_price
                final_klines = state_manager.last_klines
                
                print(f"[TICK 2+] Precio final: {final_price}")
                print(f"[TICK 2+] Klines: {len(final_klines) if final_klines else 0} velas")
                print(f"[TICK 2+] Backend llamado {call_count[0]} veces")
                
                # Verificaciones
                assert call_count[0] >= 2, f"Expected >= 2 backend calls, got {call_count[0]}"
                assert first_price != final_price, "Precio debe haber cambiado"
                assert state_manager.last_klines is not None, "Klines deben estar cacheadas"
                
                print()
                print("[OK] Cache poll actualiza correctamente cada ~5s")


def test_status_no_side_effects():
    """
    Verifica que llamar status() no hace nuevas llamadas al backend.
    """
    print()
    print("=" * 70)
    print("TEST: Status Sin Side Effects")
    print("=" * 70)
    
    # Setear valores cacheados
    state_manager.current_price = 20.0
    state_manager.last_klines = [[0, "19.0", "20.0", "18.5", "19.5", "100", 0]]
    state_manager.wallet_usdt = 1000.0
    state_manager.wallet_link = 10.0
    
    call_count = [0]
    
    def mock_get_price(symbol):
        call_count[0] += 1
        return 20.0
    
    # Patch backend
    with patch('display_manager.be.get_price', side_effect=mock_get_price):
        # Llamar display_status (equivalente a status/s)
        from display_manager import display_status
        
        # Capturar stdout para no imprimir en test
        import io
        from contextlib import redirect_stdout
        
        f = io.StringIO()
        with redirect_stdout(f):
            display_status()
        
        output = f.getvalue()
        
        # Verificar que NO se llamó al backend
        assert call_count[0] == 0, f"status() no debe llamar al backend, pero lo llamó {call_count[0]} veces"
        
        # Verificar que el output contiene el precio cacheado
        assert "20.0" in output or "20.00" in output, "Output debe contener el precio cacheado"
        
        # Verificar que NO contiene STALE
        assert "STALE" not in output, "Output no debe contener 'STALE'"
        assert "t-" not in output or "t-0s" in output, "Output no debe contener indicadores de tiempo obsoletos"
        
        print()
        print("[OK] status() solo lee del cache, sin llamadas backend")
        print("[OK] No hay indicadores STALE en el output")


if __name__ == "__main__":
    print()
    print("=" * 70)
    print("TESTS: Cache Poll Simple")
    print("=" * 70)
    
    tests = [
        test_cache_poll_updates,
        test_status_no_side_effects,
    ]
    
    failed = []
    for test in tests:
        try:
            test()
        except AssertionError as e:
            print(f"\n[FAIL] {test.__name__}: {e}\n")
            failed.append(test.__name__)
        except Exception as e:
            print(f"\n[ERROR] {test.__name__}: {e}\n")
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

