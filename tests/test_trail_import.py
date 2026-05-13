"""
Test a prueba de balas: trail_manager debe importar sin excepciones.
"""
import os
import sys

# Forzar paper mode
os.environ["ALPHA_ENV"] = "paper"


def test_trail_manager_imports():
    """trail_manager debe importar sin explotar."""
    try:
        import trail_manager
        print("[OK] trail_manager import OK")
        
        # Verificar que tenga las funciones importadas del backend
        required_imports = [
            'get_klines', 'send_market_sell', 'get_order', 
            'cancel_order', 'get_symbol_filters'
        ]
        
        for name in required_imports:
            assert hasattr(trail_manager, name), f"trail_manager no tiene {name}"
        
        print(f"[OK] trail_manager tiene todos los imports del backend: {required_imports}")
        
    except ImportError as e:
        print(f"[FAIL] ImportError al importar trail_manager: {e}")
        raise
    except Exception as e:
        print(f"[ERROR] Excepción inesperada: {e}")
        raise


if __name__ == "__main__":
    print("=" * 70)
    print("TEST: Trail Manager Import")
    print("=" * 70)
    print()
    
    try:
        test_trail_manager_imports()
        print("\n" + "=" * 70)
        print("[OK] TEST PASÓ")
        print("=" * 70)
        sys.exit(0)
    except Exception:
        print("\n" + "=" * 70)
        print("[FAIL] TEST FALLÓ")
        print("=" * 70)
        import traceback
        traceback.print_exc()
        sys.exit(1)



