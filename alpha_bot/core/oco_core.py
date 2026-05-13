from dataclasses import dataclass
from typing import Dict, Literal

Side = Literal["long", "short"]

@dataclass(frozen=True)
class OCOParams:
    side: Side
    qty: float
    entry_price: float
    take_profit_price: float
    stop_loss_price: float

def _client_id(prefix: str, p: OCOParams) -> str:
    return f"{prefix}-{p.side}-{p.qty:.8f}-{p.entry_price:.8f}-{p.take_profit_price:.8f}-{p.stop_loss_price:.8f}"

def build_oco(p: OCOParams) -> Dict[str, Dict]:
    if p.side == "long":
        assert p.take_profit_price > p.entry_price
        assert p.stop_loss_price < p.entry_price
        tp = {"type": "LIMIT", "side": "SELL", "qty": p.qty, "price": p.take_profit_price,
              "client_order_id": _client_id("TP", p)}
        sl = {"type": "STOP_MARKET", "side": "SELL", "qty": p.qty, "stop_price": p.stop_loss_price,
              "client_order_id": _client_id("SL", p)}
    else:
        assert p.take_profit_price < p.entry_price
        assert p.stop_loss_price > p.entry_price
        tp = {"type": "LIMIT", "side": "BUY", "qty": p.qty, "price": p.take_profit_price,
              "client_order_id": _client_id("TP", p)}
        sl = {"type": "STOP_MARKET", "side": "BUY", "qty": p.qty, "stop_price": p.stop_loss_price,
              "client_order_id": _client_id("SL", p)}
    return {"tp": tp, "sl": sl}
