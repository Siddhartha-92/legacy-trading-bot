from dataclasses import dataclass
from typing import Literal, Tuple

Side = Literal["long", "short"]

@dataclass
class TrailingState:
    side: Side
    entry_price: float
    trail_pct: float
    high_watermark: float
    stop_price: float

def init_trailing(side: Side, entry_price: float, trail_pct: float) -> TrailingState:
    if side == "long":
        return TrailingState(side, entry_price, trail_pct, entry_price, entry_price * (1 - trail_pct))
    else:
        return TrailingState(side, entry_price, trail_pct, entry_price, entry_price * (1 + trail_pct))

def step(price: float, st: TrailingState) -> Tuple[TrailingState, bool]:
    if st.side == "long":
        if price > st.high_watermark:
            st.high_watermark = price
            st.stop_price = st.high_watermark * (1 - st.trail_pct)
        triggered = price <= st.stop_price
    else:
        if price < st.high_watermark:
            st.high_watermark = price
            st.stop_price = st.high_watermark * (1 + st.trail_pct)
        triggered = price >= st.stop_price
    return st, triggered
