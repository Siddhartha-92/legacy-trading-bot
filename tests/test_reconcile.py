import os


def test_reconcile_open_orders(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    import state_manager as sm
    from order_manager import reconcile_open_orders
    from alpha_bot.adapters import backend as be

    # Reset estado local
    with sm.state_lock:
        sm.orders.clear()
        sm.order_id_counter = 1
    sm.save_state()

    # Mock de get_open_orders que retorna órdenes NEW en API
    def fake_get_open_orders(symbol):
        return [
            {
                "orderId": "1001",
                "symbol": symbol,
                "status": "NEW",
                "price": "20.00",
                "origQty": "5.0",
            },
            {
                "orderId": "1002",
                "symbol": symbol,
                "status": "NEW",
                "price": "21.00",
                "origQty": "3.0",
            },
        ]

    monkeypatch.setattr(be, "get_open_orders", fake_get_open_orders)

    # Reconciliar: deberían recuperarse 2 órdenes
    reconcile_open_orders("LINKUSDT")

    with sm.state_lock:
        assert len(sm.orders) == 2, "Deberían haberse creado 2 placeholders"
        assert any(o.get("binance_id") == "1001" for o in sm.orders)
        assert any(o.get("binance_id") == "1002" for o in sm.orders)


def test_reconcile_updates_status(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    import state_manager as sm
    from order_manager import reconcile_open_orders
    from alpha_bot.adapters import backend as be

    # Crear orden local con estado NEW
    with sm.state_lock:
        sm.orders.clear()
        sm.order_id_counter = 1
        sm.orders.append({
            "internal_id": 1,
            "binance_id": "2001",
            "status": "NEW",
            "limit_price": 19.0,
            "usdt_invest": 95.0,
            "quantity": 5.0,
        })
    sm.save_state()

    # Mock: orden aparece como PARTIALLY_FILLED en API (estado realista en get_open_orders)
    def fake_get_open_orders(symbol):
        return [
            {
                "orderId": "2001",
                "symbol": symbol,
                "status": "PARTIALLY_FILLED",
                "price": "19.00",
                "origQty": "5.0",
            },
        ]

    # Mock de get_order para evitar consulta individual fallida
    def fake_get_order(symbol, order_id):
        return {
            "orderId": order_id,
            "symbol": symbol,
            "status": "PARTIALLY_FILLED",
            "price": "19.00",
            "origQty": "5.0",
        }

    monkeypatch.setattr(be, "get_open_orders", fake_get_open_orders)
    monkeypatch.setattr(be, "get_order", fake_get_order)

    reconcile_open_orders("LINKUSDT")

    with sm.state_lock:
        o = next((x for x in sm.orders if x.get("binance_id") == "2001"), None)
        assert o, "Orden 2001 debería existir"
        assert (o.get("status") or "").upper() == "PARTIALLY_FILLED", "Estado debería actualizarse a PARTIALLY_FILLED"

