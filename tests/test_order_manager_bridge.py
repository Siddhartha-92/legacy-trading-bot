import pytest

# Si al importar order_manager faltan dependencias (ej. binance) en CI, saltamos este test.
try:
    from order_manager import make_oco  # integra el bridge dentro del módulo legacy
except Exception as e:
    pytest.skip(f"Skipping integration test (optional deps missing): {e}", allow_module_level=True)

def test_make_oco_mapping_basic():
    oco = make_oco("long", 1.0, 100.0, 110.0, 95.0)

    # Claves esperadas
    assert "tp" in oco and "sl" in oco

    tp, sl = oco["tp"], oco["sl"]

    # Tipos y lados esperados para una posición long
    assert tp["type"] == "LIMIT" and tp["side"] == "SELL"
    assert sl["type"] == "STOP_MARKET" and sl["side"] == "SELL"

    # Precios correctos
    assert tp["price"] == 110.0
    assert sl["stop_price"] == 95.0

    # Idempotencia del client_id (determinístico)
    oco2 = make_oco("long", 1.0, 100.0, 110.0, 95.0)
    assert tp["client_order_id"] == oco2["tp"]["client_order_id"]
