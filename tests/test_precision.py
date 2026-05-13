import os


def test_quantize_and_min_notional(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters.formatters import (
        quantize_price,
        quantize_qty,
        ensure_min_notional,
    )
    from alpha_bot.adapters import backend as be

    symbol = "LINKUSDT"

    # Mockear filtros (tick=0.01, step=0.01, minNotional=5.00)
    def fake_filters(_):
        return {
            "price": {"tickSize": 0.01},
            "lot": {"stepSize": 0.01, "minQty": 0.0, "maxQty": 1e9},
            "minNotional": {"minNotional": 5.0},
            "tickSize": 0.01,
            "stepSize": 0.01,
            "minNotional": 5.0,
        }

    monkeypatch.setattr(be, "get_symbol_filters", fake_filters)

    # Precio con demasiados decimales
    assert quantize_price(symbol, 1.239999) == 1.23

    # Qty con demasiados decimales
    assert quantize_qty(symbol, 0.123456) == 0.12

    # minNotional 5.0: si price=1.23, qty debe subir hasta >= 5/1.23 ≈ 4.065 → 4.06 (down) no alcanza, redondeo down al step
    p = quantize_price(symbol, 1.23)
    q = quantize_qty(symbol, 1.0)
    q2 = ensure_min_notional(symbol, p, q)
    assert q2 >= 4.06





