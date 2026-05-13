from __future__ import annotations

import pytest

from alpha_bot.safety import assert_live_trade_allowed, LiveTradeBlocked


@pytest.mark.parametrize(
    "envs,allowed",
    [
        ({"ALPHA_ENV": "live", "DRY_RUN": "0", "LIVE_ALLOW_TRADE": "1"}, True),
        ({"ALPHA_ENV": "live", "DRY_RUN": "1", "LIVE_ALLOW_TRADE": "1"}, False),
        ({"ALPHA_ENV": "live", "DRY_RUN": "0", "LIVE_ALLOW_TRADE": "0"}, False),
        ({"ALPHA_ENV": "paper", "DRY_RUN": "0", "LIVE_ALLOW_TRADE": "1"}, False),
    ],
)
def test_live_guard_basic(envs, allowed, monkeypatch):
    for key, value in envs.items():
        monkeypatch.setenv(key, value)
    if allowed:
        assert_live_trade_allowed("BTCUSDT", 0.0001, notional_usdt=1.0)
    else:
        with pytest.raises(LiveTradeBlocked):
            assert_live_trade_allowed("BTCUSDT", 0.0001, notional_usdt=1.0)


def test_live_guard_notional(monkeypatch):
    monkeypatch.setenv("ALPHA_ENV", "live")
    monkeypatch.setenv("DRY_RUN", "0")
    monkeypatch.setenv("LIVE_ALLOW_TRADE", "1")
    monkeypatch.setenv("MAX_ORDER_NOTIONAL_USDT", "10")
    with pytest.raises(LiveTradeBlocked):
        assert_live_trade_allowed("BTCUSDT", 1.0, notional_usdt=11.0)

