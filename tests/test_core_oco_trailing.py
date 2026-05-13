from alpha_bot.core.oco_core import OCOParams, build_oco
from alpha_bot.core.trailing_core import init_trailing, step


def test_build_oco_long_basic():
    p = OCOParams(side="long", qty=1.0, entry_price=100.0,
                  take_profit_price=110.0, stop_loss_price=95.0)
    o = build_oco(p)
    assert o["tp"]["type"] == "LIMIT" and o["tp"]["side"] == "SELL" and o["tp"]["price"] == 110.0
    assert o["sl"]["type"] == "STOP_MARKET" and o["sl"]["side"] == "SELL" and o["sl"]["stop_price"] == 95.0
    # determinismo del ID (si llamo dos veces, es igual)
    assert o["tp"]["client_order_id"] == build_oco(p)["tp"]["client_order_id"]

def test_trailing_long_moves_up_and_triggers():
    st = init_trailing(side="long", entry_price=100.0, trail_pct=0.05)
    st, trig = step(110.0, st)      # sube, el stop trailing sube
    assert not trig and round(st.stop_price, 2) == 104.50
    st, trig = step(104.40, st)     # cae por debajo del stop → dispara
    assert trig
