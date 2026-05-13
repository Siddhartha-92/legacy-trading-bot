# scripts/smoke_test_testnet.py

from alpha_bot.cfg.env import load_config
load_config()
from alpha_bot.adapters import backend as be

print(f"BACKEND: {be.BACKEND}")

# 1) Cuenta (firma OK)
acct = be.get_account()
print("✔ account OK (tiene balances):", isinstance(acct, dict))

# 2) Crear LIMIT BUY en BNBUSDT que NO se ejecute (queda OPEN)
#    Elegimos price bajo y qty suficiente para minNotional≈10 USDT
symbol = "BNBUSDT"
limit_price = 300.0   # bajo para que NO ejecute (ej: si BNB ~600 en testnet)
qty = 0.04            # 0.04*300 = 12 USDT (≥10), evita error de minNotional

order = be.send_limit_buy(symbol, qty, limit_price)
print("✔ limit buy colocada:", order)

# 3) Ver OPEN ORDERS
opens = be.get_open_orders()
print("✔ open orders:", opens)

# 4) Cancelar esa orden
oid = order.get("orderId") or order.get("order_id") or order.get("id")
if oid is None:
    raise RuntimeError("No encontré orderId en la respuesta de send_limit_buy")

be.cancel_order(symbol, oid)
print(f"✔ orden {oid} cancelada")

# 5) Confirmar que ya no está en OPEN
opens2 = be.get_open_orders()
print("✔ open orders (post-cancel):", opens2)

print("SMOKE TESTNET ✅")
