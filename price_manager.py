# File: price_manager.py
"""
Price manager simplificado: una sola fuente de verdad.

Polling unificado cada 5s que actualiza:
- current_price (ticker) - de market_data
- last_klines (últimas 5 velas 1m) - de market_data
- balances API - de backend (para cuenta)

El resto del bot consume exclusivamente este cache.
"""
import time
import threading
from typing import Optional

import state_manager
from config import config
from alpha_bot.adapters import backend as be  # Para balances/cuenta
from alpha_bot.adapters import market_data as md  # Para precios/klines
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

POLL_INTERVAL = 5  # segundos - intervalo de polling unificado
SYMBOL = config.get("symbol", "LINKUSDT")


def _poll_data_once():
    """
    Polling unificado: actualiza precio, klines y balances en state_manager.
    
    Fuentes:
    - Precio/Klines: market_data (mainnet o testnet según DATA_SOURCE)
    - Balances: backend (paper/testnet/live según ALPHA_ENV)
    
    Si falla, conserva el cache anterior (no crashea).
    """
    try:
        # 1) Precio ticker (de market_data)
        price = md.get_price(SYMBOL)
        state_manager.current_price = float(price)
        
        # 2) Timestamp del poll (ANTES de klines/balances por si fallan)
        state_manager.last_poll_ts = time.time()
        
        # 3) Últimas 5 velas 1m (de market_data)
        klines = md.get_klines(SYMBOL, "1m", limit=5) or []
        state_manager.last_klines = klines
        
        # Mantener compatibilidad con código legacy que lee last_kline_high/low
        if klines:
            last_kline = klines[-1]
            state_manager.last_kline_high = float(last_kline[2])
            state_manager.last_kline_low = float(last_kline[3])
        else:
            logger.warning("klines(1m) vacío en poll; solo se usará precio cache para cruce")
        
        # 4) Balances API (de backend - para cuenta)
        try:
            balances = be.get_account_balances()
            state_manager.wallet_api = balances
            
            # Aliases para compatibilidad
            state_manager.usdt_free = float(balances.get("USDT", 0.0))
            state_manager.link_free = float(balances.get("LINK", 0.0))
            state_manager.bnb_free = float(balances.get("BNB", 0.0))
        except Exception as e:
            logger.debug(f"Error obteniendo balances: {e}")
        
    except Exception as e:
        # Si falla, conservamos el cache anterior
        logger.debug(f"Poll error: {e} (conservando cache anterior)")


def start_data_poll_loop():
    """
    Inicia el loop de polling unificado en un thread daemon.
    Actualiza precio, klines y balances cada POLL_INTERVAL segundos.
    """
    def _poll_loop():
        logger.info(f"Data poll loop iniciado (interval={POLL_INTERVAL}s, symbol={SYMBOL})")
        while True:
            _poll_data_once()
            time.sleep(POLL_INTERVAL)
    
    poll_thread = threading.Thread(target=_poll_loop, daemon=True, name="DataPollThread")
    poll_thread.start()


# Alias legacy para compatibilidad con main.py
def price_loop():
    """Alias legacy: usar start_data_poll_loop() en código nuevo."""
    start_data_poll_loop()
    # Keep main thread alive
    while True:
        time.sleep(60)


# === A.3 additions ===

last_poll_error: Optional[str] = None


def poll_once(symbol: Optional[str] = None) -> bool:
    """
    Hace un fetch de precio/klines 1m y actualiza el cache en state_manager.
    Devuelve True si todo OK, False si hubo error (y setea last_poll_error).
    """
    global last_poll_error
    sym = (symbol or getattr(state_manager, "symbol", None) or SYMBOL).upper()
    try:
        px = float(md.get_price(sym))
        try:
            kl = md.get_klines(sym, interval="1m", limit=5)
        except Exception:
            kl = []
        state_manager.current_price = px
        state_manager.last_poll_ts = time.time()
        state_manager.last_klines = kl or []
        last_poll_error = None
        return True
    except Exception as e:
        last_poll_error = str(e)
        return False
