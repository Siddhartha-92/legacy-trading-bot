from __future__ import annotations

import os
import time
import threading
import random
from typing import Callable, Optional

from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

# Estado global del stream
_stream_thread: Optional[threading.Thread] = None
_stream_stop_event = threading.Event()
_current_symbol: Optional[str] = None
_current_callback: Optional[Callable[[float, float], None]] = None


def start_price_stream(symbol: str, on_tick: Callable[[float, float], None]) -> None:
    """
    Inicia un stream de precios para el símbolo dado.
    on_tick(price, timestamp) se llama cada vez que hay un nuevo precio.
    
    Implementación según backend:
    - mock: genera ticks sintéticos cada 1s con ruido.
    - testnet/live: websocket o REST poll con backoff.
    """
    global _stream_thread, _current_symbol, _current_callback

    if _stream_thread and _stream_thread.is_alive():
        logger.warning("Stream ya está corriendo. Detené primero con stop_price_stream().")
        return

    _current_symbol = symbol
    _current_callback = on_tick
    _stream_stop_event.clear()

    from alpha_bot.adapters.backend import BACKEND

    if BACKEND == "mock":
        _stream_thread = threading.Thread(target=_mock_stream_worker, daemon=True, name="MockPriceStream")
    else:
        # testnet/live: intentar websocket, fallback a REST
        _stream_thread = threading.Thread(target=_binance_stream_worker, daemon=True, name="BinancePriceStream")

    _stream_thread.start()
    logger.info(f"Stream de precios iniciado para {symbol} (backend={BACKEND})")


def stop_price_stream() -> None:
    """Detiene el stream de precios activo."""
    global _stream_thread

    if not _stream_thread or not _stream_thread.is_alive():
        logger.info("Stream no está corriendo.")
        return

    _stream_stop_event.set()
    _stream_thread.join(timeout=3.0)
    _stream_thread = None
    logger.info("Stream de precios detenido.")


def _mock_stream_worker() -> None:
    """Worker para backend mock: genera ticks sintéticos con ruido."""
    from alpha_bot.adapters import backend as be

    symbol = _current_symbol
    callback = _current_callback

    if not symbol or not callback:
        return

    # Precio base
    try:
        base_price = be.get_price(symbol)
    except Exception:
        base_price = 10.0

    logger.info(f"Mock stream iniciado para {symbol} con precio base {base_price}")

    while not _stream_stop_event.is_set():
        try:
            # Ruido: +/- 0.1%
            noise = random.uniform(-0.001, 0.001)
            price = base_price * (1.0 + noise)
            ts = time.time()
            callback(price, ts)
        except Exception as e:
            logger.warning(f"Mock stream: error en callback: {e}")

        time.sleep(1.0)


def _binance_stream_worker() -> None:
    """Worker para testnet/live: intenta websocket, fallback a REST."""
    from alpha_bot.adapters import backend as be

    symbol = _current_symbol
    callback = _current_callback

    if not symbol or not callback:
        return

    # Intentar websocket si está disponible
    use_ws = os.getenv("USE_WS", "0") == "1"
    if use_ws:
        try:
            _binance_ws_stream(symbol, callback)
            return
        except Exception as e:
            logger.warning(f"Websocket falló, caigo a REST poll: {e}")

    # Fallback: REST poll con backoff
    _binance_rest_poll(symbol, callback)


def _binance_ws_stream(symbol: str, callback: Callable[[float, float], None]) -> None:
    """Websocket stream para Binance (requiere lib adicional o implementación custom)."""
    # TODO: implementar con python-binance WebsocketManager o websocket-client
    # Por ahora, lanzar NotImplementedError para caer a REST
    raise NotImplementedError("Websocket stream no implementado aún; usar REST poll.")


def _binance_rest_poll(symbol: str, callback: Callable[[float, float], None]) -> None:
    """REST polling con backoff para testnet/live."""
    from alpha_bot.adapters import backend as be

    backoff = 1.0
    max_backoff = 30.0

    logger.info(f"Iniciando REST poll para {symbol} (intervalo inicial {backoff}s)")

    while not _stream_stop_event.is_set():
        try:
            price = be.get_price(symbol)
            ts = time.time()
            callback(price, ts)
            backoff = 1.0  # reset al éxito
        except Exception as e:
            logger.warning(f"REST poll error: {e}")
            backoff = min(backoff * 2, max_backoff)

        time.sleep(backoff)




