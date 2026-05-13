"""
Test de integración: trail_manager con la nueva API del backend.
"""
import os
import sys

# Configurar env antes de imports
os.environ["ALPHA_ENV"] = "paper"

def test_trail_manager_imports():
    """Verifica que trail_manager pueda importar todo lo necesario del backend."""
    try:
        import trail_manager
        print("[OK] trail_manager importa correctamente")
        
        # Verificar que las funciones importadas estén disponibles
        required_imports = [
            'get_klines',
            'send_market_sell',
            'get_order',
            'cancel_order',
            'get_symbol_filters'
        ]
        
        for fname in required_imports:
            # Las funciones están importadas en trail_manager
            assert fname in dir(trail_manager), f"Falta {fname} en trail_manager"
            print(f"  [OK] {fname} disponible")
        
        return True
    except Exception as e:
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False


def test_get_klines_from_trail_manager():
    """Verifica que get_klines funcione desde trail_manager."""
    try:
        from alpha_bot.adapters.backend import get_klines
        
        # Obtener klines como lo haría trail_manager
        klines = get_klines("LINKUSDT", "1m", limit=5)
        assert len(klines) == 5, f"Esperaba 5 velas, obtuvo {len(klines)}"
        
        # Verificar formato
        candle = klines[0]
        assert len(candle) >= 7, "Vela debe tener al menos 7 elementos"
        
        print(f"[OK] get_klines devuelve {len(klines)} velas correctamente")
        print(f"  Primera vela: openTime={candle[0]}, close={candle[4]}")
        
        return True
    except Exception as e:
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("=" * 60)
    print("Test: Integración trail_manager + backend API")
    print("=" * 60)
    print()
    
    all_ok = True
    
    print("Test 1: Imports de trail_manager")
    print("-" * 60)
    if not test_trail_manager_imports():
        all_ok = False
    print()
    
    print("Test 2: get_klines desde trail_manager")
    print("-" * 60)
    if not test_get_klines_from_trail_manager():
        all_ok = False
    print()
    
    if all_ok:
        print("=" * 60)
        print("[OK] TODOS LOS TESTS DE INTEGRACION PASARON")
        print("=" * 60)
        sys.exit(0)
    else:
        print("=" * 60)
        print("[FAIL] ALGUNOS TESTS FALLARON")
        print("=" * 60)
        sys.exit(1)



