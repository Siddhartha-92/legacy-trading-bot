import os
import pytest


def test_check_symbol_valid(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.cfg.validate import check_symbol
    from alpha_bot.adapters import backend as be

    # Mock filtros válidos
    def fake_filters(symbol):
        return {
            "price": {"tickSize": 0.01},
            "lot": {"stepSize": 0.01},
            "minNotional": 5.0,
        }

    monkeypatch.setattr(be, "get_symbol_filters", fake_filters)

    # No debe lanzar
    check_symbol("LINKUSDT")


def test_check_symbol_invalid(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.cfg.validate import check_symbol
    from alpha_bot.adapters import backend as be

    # Mock que lanza error al no existir símbolo
    def fake_filters(symbol):
        raise RuntimeError(f"Symbol {symbol} not found")

    monkeypatch.setattr(be, "get_symbol_filters", fake_filters)

    with pytest.raises(RuntimeError, match="inválido o no disponible"):
        check_symbol("FAKESYMBOL")


def test_check_min_notional(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.cfg.validate import check_min_notional
    from alpha_bot.adapters import backend as be

    # Mock filtros con minNotional
    def fake_filters(symbol):
        return {
            "price": {"tickSize": 0.01},
            "lot": {"stepSize": 0.01},
            "minNotional": {"minNotional": 10.0},
        }

    monkeypatch.setattr(be, "get_symbol_filters", fake_filters)

    # No debe lanzar; sólo loguea
    check_min_notional("LINKUSDT")




