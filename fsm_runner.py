"""
FSM Runner: Loop simple que evalúa todas las OCOs cada 1s.

Lee el cache de state_manager (current_price, last_klines) y ejecuta
la lógica de trailing/SL sin hacer llamadas al backend.
"""
import time
import threading

import state_manager
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

FSM_INTERVAL = 1.0  # evaluar cada 1s con el cache más fresco


def _run():
    """Loop principal de FSM."""
    logger.info("FSM loop iniciado (interval=%.1fs)", FSM_INTERVAL)
    
    # Import diferido para evitar ciclos
    from trail_manager import tick_all_ocos
    
    while True:
        try:
            # Evaluar todas las OCOs con el cache actual
            tick_all_ocos(
                state_manager.current_price,
                state_manager.last_klines or []
            )
        except Exception as e:
            logger.exception("FSM tick error: %s", e)
        
        time.sleep(FSM_INTERVAL)


def start():
    """Inicia el FSM runner en un thread daemon."""
    th = threading.Thread(target=_run, daemon=True, name="FSM-Runner")
    th.start()
    logger.info("FSM runner thread iniciado")



