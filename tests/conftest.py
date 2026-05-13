# tests/conftest.py
import os
import pytest


@pytest.fixture(autouse=True)
def safe_env_defaults(monkeypatch):
    # Paper-on-live por defecto (datos reales, órdenes simuladas)
    monkeypatch.setenv("ALPHA_ENV", "paper")
    monkeypatch.setenv("DATA_SOURCE", "mainnet")
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("PYTHONUTF8", "1")
    monkeypatch.setenv("MAX_ORDER_NOTIONAL_USDT", "100")
    monkeypatch.delenv("MAX_DAILY_NOTIONAL_USDT", raising=False)

    # Reset de consumo diario acumulado para modo seguro
    try:
        import state_manager as sm
        with sm.state_lock:
            sm.daily_notional_date = None
            sm.daily_notional_used = 0.0
    except Exception:
        pass
    yield

