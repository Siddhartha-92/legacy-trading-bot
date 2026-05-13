# File: binance_interface.py
import logging
import os
import time

from binance.client import Client
from binance.exceptions import BinanceAPIException
from dotenv import load_dotenv

from config import config  # imports locales al final del bloque

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Inicialización del cliente Binance
# ------------------------------------------------------------------
load_dotenv('Keys.env')
API_KEY = os.getenv('API_KEY')
API_SECRET = os.getenv('API_SECRET')

READ_ONLY = os.getenv("READ_ONLY", "1") == "1"  # por defecto en modo seguro
USE_TESTNET = os.getenv("BINANCE_TESTNET", "0") == "1"

client = Client(API_KEY, API_SECRET, testnet=USE_TESTNET)  # crea el cliente UNA sola vez

# Timeout en segundos antes de fallback a MARKET

FALLBACK_TIMEOUT = config.get('fallback_timeout', 10)

def _ensure_writable() -> None:
    if READ_ONLY:
        raise RuntimeError("READ_ONLY=1: bloqueado el envío de órdenes")


def get_klines(symbol: str, interval: str = "1m", limit: int = 1) -> list:
    """
    Devuelve la lista de velas (klines) más recientes para un par.
    Cada kline es: [ openTime, open, high, low, close, volume, ... ]
    """
    try:
        return client.get_klines(symbol=symbol, interval=interval, limit=limit)
    except BinanceAPIException as e:
        logging.error(f"Error get_klines: {e}")
        return []

def get_link_price():
    try:
        ticker = client.get_symbol_ticker(symbol=config['symbol'])
        return float(ticker['price'])
    except BinanceAPIException as e:
        logging.error(f"Error get_link_price: {e}")
        return None


def get_account():
    try:
        return client.get_account()
    except BinanceAPIException as e:
        logging.error(f"Error get_account: {e}")
        raise


def send_limit_buy(symbol, qty, price):
    try:
        return client.create_order(
            symbol=symbol,
            side="BUY",
            type="LIMIT",
            timeInForce="GTC",
            quantity=qty,
            price=str(price)
        )
    except BinanceAPIException as e:
        logging.error(f"Error send_limit_buy: {e}")
        raise


def send_limit_sell(symbol, qty, price):
    try:
        return client.create_order(
            symbol=symbol,
            side="SELL",
            type="LIMIT",
            timeInForce="GTC",
            quantity=qty,
            price=str(price)
        )
    except BinanceAPIException as e:
        logging.error(f"Error send_limit_sell: {e}")
        raise


def send_market_sell(symbol, qty):
    try:
        return client.create_order(
            symbol=symbol,
            side="SELL",
            type="MARKET",
            quantity=qty
        )
    except BinanceAPIException as e:
        logging.error(f"Error send_market_sell: {e}")
        raise


def cancel_order(symbol, order_id):
    try:
        return client.cancel_order(symbol=symbol, orderId=order_id)
    except BinanceAPIException as e:
        logging.error(f"Error cancel_order {order_id}: {e}")
        raise


def get_open_orders(symbol: str):
    """Devuelve órdenes abiertas reales en Binance (o testnet si BINANCE_TESTNET=1)."""
    try:
        return client.get_open_orders(symbol=symbol)
    except BinanceAPIException as e:
        logging.error(f"Error get_open_orders: {e}")
        return []

def get_order(symbol: str, order_id):
    """Ya la tenés; la dejo aquí por si falta."""
    try:
        return client.get_order(symbol=symbol, orderId=order_id)
    except BinanceAPIException as e:
        logging.error(f"Error get_order {order_id}: {e}")
        raise


def send_limit_buy_with_oco_on_fill(symbol, qty, limit_price, trailing_pct, fixed_sl, activation_price):
    resp = send_limit_buy(symbol, qty, limit_price)
    order_id = resp['orderId']
    start = time.time()
    fills = []
    executed_by = 'FILLED'
    while time.time() - start < FALLBACK_TIMEOUT:
        info = get_order(symbol, order_id)
        if info.get('status') == 'FILLED':
            fills = info.get('fills', [])
            break
        time.sleep(0.5)
    else:
        cancel_order(symbol, order_id)
        m = send_market_sell(symbol, qty)
        fills = m.get('fills', [])
        executed_by = 'MARKET FALLBACK'
    total_qty = sum(float(f['qty']) for f in fills)
    total_value = sum(float(f['qty'])*float(f['price']) for f in fills)
    avg_price = total_value/total_qty if total_qty else 0.0
    executed_at = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
    result = {
        'order_id': order_id,
        'executed_by': executed_by,
        'avg_price': avg_price,
        'total_qty': total_qty,
        'total_value': total_value,
        'executed_at': executed_at,
        'trailing_pct': trailing_pct,
        'fixed_sl': fixed_sl,
        'activation_price': activation_price
    }
    logging.info(f"send_limit_buy_with_oco_on_fill → {result}")
    return result

def get_symbol_filters() -> dict:
    """
    Devuelve los filtros LOT_SIZE y MIN_NOTIONAL para el símbolo en config['symbol'].
    En caso de error transitorio, reintenta hasta 3 veces antes de devolver valores por defecto.
    """
    symbol = config['symbol']
    attempts = 3
    while attempts > 0:
        try:
            info = client.get_symbol_info(symbol)
            if not info or 'filters' not in info:
                raise BinanceAPIException(None, f"No se obtuvieron filtros de {symbol}")

            out = {}
            for f in info['filters']:
                if f['filterType'] == 'LOT_SIZE':
                    out['stepSize']   = float(f['stepSize'])
                    out['minQty']     = float(f['minQty'])
                elif f['filterType'] == 'MIN_NOTIONAL':
                    out['minNotional'] = float(f['minNotional'])
            return out

        except Exception as e:
            attempts -= 1
            logger.info(f"[binance_interface] get_symbol_filters error ({e}), reintentando… ({attempts} restantes)")
            time.sleep(1)

    # Si agotamos los reintentos, devolvemos fallback razonable
    logging.error(f"[binance_interface] get_symbol_filters: fallo tras varios intentos para {symbol}, usando valores por defecto")
    return {
        'stepSize':    0.001,
        'minQty':      0.001,
        'minNotional': 10.0
    }    