# scripts/smoke_live_ping.py
import os
from datetime import datetime, timezone

from binance.client import Client
from dotenv import load_dotenv


def _env(*names, default=None):
    """Devuelve la primera variable de entorno definida en names."""
    for n in names:
        v = os.getenv(n)
        if v:
            return v
    return default


def main():
    # Carga Keys.env (y también respeta variables del entorno del sistema)
    load_dotenv("Keys.env")

    api_key = _env("API_KEY", "BINANCE_API_KEY")
    api_secret = _env("API_SECRET", "BINANCE_API_SECRET")
    symbol = _env("SYMBOL", default="LINKUSDT")

    if not api_key or not api_secret:
        print("❌ Faltan API_KEY/API_SECRET en Keys.env (o no están en el entorno).")
        print("   Ejemplo de Keys.env:\n   API_KEY=tu_key\n   API_SECRET=tu_secret\n   SYMBOL=LINKUSDT")
        return

    try:
        client = Client(api_key, api_secret)

        # Ping + hora del servidor
        client.ping()
        st = client.get_server_time()
        server_ts = datetime.fromtimestamp(st["serverTime"] / 1000, tz=timezone.utc)

        # Precio spot del símbolo principal
        ticker = client.get_symbol_ticker(symbol=symbol)
        price = float(ticker["price"])

        # Balances (solo lectura)
        acct = client.get_account()
        def bal(asset):
            for b in acct["balances"]:
                if b["asset"] == asset:
                    return float(b["free"]), float(b["locked"])
            return 0.0, 0.0

        link_free, link_locked = bal("LINK")
        usdt_free, usdt_locked = bal("USDT")

        print(f"✅ Conectado a Binance — ServerTime: {server_ts.isoformat()}")
        print(f"💱 {symbol} = {price}")
        print(f"💼 Balances → LINK: {link_free} free / {link_locked} locked | USDT: {usdt_free} free / {usdt_locked} locked")
        print("ℹ️  Solo lectura. No se envió ninguna orden.")
    except Exception as e:
        print("❌ Error de conectividad:", type(e).__name__, "-", str(e))


if __name__ == "__main__":
    main()
