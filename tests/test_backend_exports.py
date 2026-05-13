"""
Tests a prueba de balas para verificar exports del backend.
Si algo falta, el test DEBE fallar.
"""
import os
import sys

# Forzar modo paper para tests
os.environ["ALPHA_ENV"] = "paper"

import alpha_bot.adapters.backend as be


def test_backend_exports():
    """Verifica que TODOS los exports requeridos estén presentes."""
    required = [
        "get_price",
        "place_limit_buy",
        "cancel_order",
        "get_order",
        "send_market_sell",
        "get_klines",
        "get_account_balances",
        "get_key_fingerprint",
        "get_symbol_filters"
    ]
    
    missing = [n for n in required if not hasattr(be, n)]
    assert not missing, f"faltan exports en backend: {missing}"
    
    # Verificar que son callables
    for name in required:
        fn = getattr(be, name)
        assert callable(fn), f"{name} existe pero no es callable"
    
    print(f"[OK] Todos los {len(required)} exports requeridos están presentes y son callable")


def test_get_klines_smoke_mock():
    """Test de humo: get_klines debe funcionar en modo mock."""
    os.environ["ALPHA_ENV"] = "paper"
    
    ks = be.get_klines("LINKUSDT", "1m", limit=5)
    assert isinstance(ks, list), f"get_klines debe devolver lista, obtuvo {type(ks)}"
    assert len(ks) == 5, f"get_klines con limit=5 debe devolver 5 velas, obtuvo {len(ks)}"
    
    # Verificar formato de vela
    assert len(ks[0]) >= 7, "Cada vela debe tener al menos 7 elementos"
    
    print(f"[OK] get_klines retorna {len(ks)} velas en formato correcto")


def test_backend_all_exports():
    """Verifica que __all__ contenga los exports principales."""
    all_exports = getattr(be, "__all__", None)
    assert all_exports is not None, "backend.py debe tener __all__ definido"
    
    required_in_all = [
        "get_price", "place_limit_buy", "cancel_order", "get_order",
        "send_market_sell", "get_klines", "get_account_balances",
        "get_key_fingerprint", "get_symbol_filters"
    ]
    
    missing = [n for n in required_in_all if n not in all_exports]
    assert not missing, f"faltan en __all__: {missing}"
    
    print(f"[OK] __all__ contiene todos los exports requeridos")


def test_get_account_balances():
    """Test de humo: get_account_balances debe funcionar."""
    balances = be.get_account_balances()
    assert isinstance(balances, dict), f"get_account_balances debe devolver dict, obtuvo {type(balances)}"
    print(f"[OK] get_account_balances retorna dict: {balances}")


def test_get_key_fingerprint():
    """Test de humo: get_key_fingerprint debe funcionar."""
    fp = be.get_key_fingerprint()
    assert isinstance(fp, str), f"get_key_fingerprint debe devolver str, obtuvo {type(fp)}"
    assert len(fp) > 0, "get_key_fingerprint no debe estar vacío"
    print(f"[OK] get_key_fingerprint retorna: {fp}")


if __name__ == "__main__":
    print("=" * 70)
    print("TEST: Backend Exports (A Prueba de Balas)")
    print("=" * 70)
    print()
    
    tests = [
        test_backend_exports,
        test_get_klines_smoke_mock,
        test_backend_all_exports,
        test_get_account_balances,
        test_get_key_fingerprint,
    ]
    
    failed = []
    for test in tests:
        try:
            print(f"Ejecutando: {test.__name__}")
            test()
            print()
        except AssertionError as e:
            print(f"[FAIL] {e}\n")
            failed.append(test.__name__)
        except Exception as e:
            print(f"[ERROR] {e}\n")
            failed.append(test.__name__)
    
    print("=" * 70)
    if failed:
        print(f"[FAIL] {len(failed)} tests fallaron: {failed}")
        sys.exit(1)
    else:
        print("[OK] TODOS LOS TESTS PASARON")
        sys.exit(0)
