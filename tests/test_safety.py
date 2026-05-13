import os
import pytest


def test_safety_max_order_notional(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"
    os.environ["MAX_ORDER_NOTIONAL_USDT"] = "50.0"

    from alpha_bot.cfg.validate import safety_check_limits

    # Notional 40 (dentro del límite)
    safety_check_limits("LINKUSDT", 40.0)

    # Notional 60 (supera límite)
    with pytest.raises(RuntimeError, match="supera el límite MAX_ORDER_NOTIONAL_USDT"):
        safety_check_limits("LINKUSDT", 60.0)


def test_safety_max_daily_notional(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"
    os.environ["MAX_DAILY_NOTIONAL_USDT"] = "100.0"

    import state_manager as sm
    from alpha_bot.cfg.validate import safety_check_limits

    # Reset daily tracking
    with sm.state_lock:
        sm.daily_notional_date = None
        sm.daily_notional_used = 0.0

    # Primera orden: 40 USDT
    safety_check_limits("LINKUSDT", 40.0)

    # Segunda orden: 50 USDT (total 90, OK)
    safety_check_limits("LINKUSDT", 50.0)

    # Tercera orden: 20 USDT (total 110, supera límite)
    with pytest.raises(RuntimeError, match="Límite diario superado"):
        safety_check_limits("LINKUSDT", 20.0)


def test_safety_symbol_whitelist(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"
    os.environ["SYMBOL_WHITELIST"] = "LINKUSDT,BTCUSDT"

    from alpha_bot.cfg.validate import safety_check_limits

    # LINKUSDT permitido
    safety_check_limits("LINKUSDT", 10.0)

    # ETHUSDT no permitido
    with pytest.raises(RuntimeError, match="no está en SYMBOL_WHITELIST"):
        safety_check_limits("ETHUSDT", 10.0)




