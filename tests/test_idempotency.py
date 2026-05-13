import os


def test_retry_on_transient_error(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters import backend as be
    import order_manager as om
    import state_manager as sm

    # Reset estado
    with sm.state_lock:
        sm.orders.clear()
        sm.order_id_counter = 1
        sm.wallet_usdt = 10_000.0
        sm.wallet_locked_usdt = 0.0
    sm.save_state()

    # Mock: primer intento falla con timeout, segundo pasa
    call_count = [0]

    def fake_send_limit_buy(symbol, quantity, price, client_order_id=None):
        call_count[0] += 1
        if call_count[0] == 1:
            raise Exception("timeout: connection error")
        # Segundo intento pasa
        return {
            "orderId": 123,
            "clientOrderId": client_order_id or "mock_client",
            "symbol": symbol,
            "status": "NEW",
            "price": str(price),
            "origQty": str(quantity),
        }

    # Mock del adapter interno
    monkeypatch.setattr(be._IMPL, "send_limit_buy", fake_send_limit_buy)

    # Crear OC (debería reintentar y pasar en el 2do intento)
    om.create_oc(20.0, 100.0)

    with sm.state_lock:
        assert len(sm.orders) == 1, "Debería haber exactamente 1 orden tras reintentos"
        assert call_count[0] == 2, "Debería haber reintentado exactamente 2 veces"


def test_duplicate_client_order_id(monkeypatch):
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters import backend as be
    import order_manager as om
    import state_manager as sm

    # Reset estado
    with sm.state_lock:
        sm.orders.clear()
        sm.order_id_counter = 1
        sm.wallet_usdt = 10_000.0
        sm.wallet_locked_usdt = 0.0
    sm.save_state()

    # Mock: siempre retorna error -2010 (clientOrderId ya existe)
    def fake_send_limit_buy(symbol, quantity, price, client_order_id=None):
        raise Exception("APIError(code=-2010): Order with the same clientOrderId already exists")

    monkeypatch.setattr(be._IMPL, "send_limit_buy", fake_send_limit_buy)

    # Crear OC (debería manejar duplicado y no crashear)
    om.create_oc(20.0, 100.0)

    with sm.state_lock:
        assert len(sm.orders) == 1, "Debería haber 1 orden tras manejar duplicado"
        o = sm.orders[0]
        # orderId placeholder cuando se recupera de duplicado
        assert o.get("binance_id") == -1 or isinstance(o.get("binance_id"), int)




