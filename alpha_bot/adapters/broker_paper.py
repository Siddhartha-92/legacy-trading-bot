from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Order:
    id: str
    side: str     # BUY | SELL
    type: str     # MARKET | LIMIT | STOP_MARKET
    qty: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    status: str = "NEW"    # NEW, FILLED, CANCELED


@dataclass
class Fill:
    order_id: str
    price: float
    qty: float


@dataclass
class PaperBroker:
    latency_ticks: int = 0
    _orders: Dict[str, Order] = field(default_factory=dict)
    _fills: List[Fill] = field(default_factory=list)
    market_price: Optional[float] = None  # última referencia de precio

    def place(self, o: Order) -> str:
        assert o.id not in self._orders, "id ya existe"
        self._orders[o.id] = o
        return o.id

    def cancel(self, order_id: str) -> None:
        if order_id in self._orders and self._orders[order_id].status == "NEW":
            self._orders[order_id].status = "CANCELED"

    def tick(self, price: float) -> None:
        """Avanza el matching con el último precio de mercado."""
        self.market_price = price
        for o in list(self._orders.values()):
            if o.status != "NEW":
                continue
            if o.type == "LIMIT" and o.price is not None:
                if (o.side == "BUY" and price <= o.price) or (o.side == "SELL" and price >= o.price):
                    self._fill(o, price)
            elif o.type == "STOP_MARKET" and o.stop_price is not None:
                if (o.side == "BUY" and price >= o.stop_price) or (o.side == "SELL" and price <= o.stop_price):
                    self._fill(o, price)

    # Azúcar para tests/manual: setear precio y tickear
    def set_market_price(self, price: float) -> None:
        self.tick(price)

    def _fill(self, o: Order, price: float) -> None:
        o.status = "FILLED"
        self._fills.append(Fill(order_id=o.id, price=price, qty=o.qty))

    def get(self, order_id: str) -> Optional[Order]:
        return self._orders.get(order_id)

    def fills(self) -> List[Fill]:
        return list(self._fills)

    def open_orders(self) -> List[Order]:
        return [o for o in self._orders.values() if o.status == "NEW"]

    def account_snapshot(self) -> dict:
        """
        Snapshot mínimo de cuenta para integraciones sencillas.
        NOTA: no gestiona balances reales ni comisiones. Para estrategias
        que dependan de PnL, extender con un simulador de balances.
        """
        return {
            "balances": [],
            "openOrders": [o.__dict__ for o in self.open_orders()],
            "fills": [f.__dict__ for f in self._fills],
            "lastPrice": self.market_price,
        }
