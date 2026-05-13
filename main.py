#!/usr/bin/env python3
# File: main.py

# === cargar .env antes de todo ===
try:
    from alpha_bot.cfg.env import load_config   # si tu env.py está en alpha_bot/cfg/env.py
except ImportError:
 
    load_config()
# =================================

import os
import sys
import threading
import time
import signal
import atexit
from alpha_bot.bootstrap_env import load_env
load_env()

import state_manager
from config import config
from console_interface import console_interface
from display_manager import display_status

HEADLESS = os.getenv("HEADLESS", "0") == "1"
NO_STDIN = not sys.stdin or not sys.stdin.isatty()
from price_manager import price_loop
from scheduler import scheduled_loop
from state_manager import load_state
from trail_manager import main_trading_loop
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

# 👇 usamos backend unificado para account/órdenes
from alpha_bot.adapters import backend as be

_wallet_sync_disabled = False
_shutdown_requested = False


def _shutdown_handler(signum=None, frame=None):
    global _shutdown_requested
    if _shutdown_requested:
        return
    _shutdown_requested = True
    logger.info("Apagado limpio solicitado...")
    try:
        state_manager.save_state()
        logger.info("Estado guardado. Apagado limpio completado.")
    except Exception as e:
        logger.error(f"Error guardando estado al apagar: {e}")
    sys.exit(0)


def wallet_sync_loop():
    global _wallet_sync_disabled
    interval = config.get('refresh_interval', 300)
    backoff = 30
    max_backoff = 600
    while True:
        if _wallet_sync_disabled:
            time.sleep(5); continue
        now = time.time()
        if now - state_manager.last_sync_time >= interval:
            # Manejo de errores y backoff
            try:
                acct = be.get_account()   # ← usar backend para testnet/live/paper
                state_manager.update_wallet_from_account(acct)
                backoff = 30  # reset backoff al éxito
            except Exception as e:
                msg = str(e)
                if "-2014" in msg or "-2015" in msg:
                    if not _wallet_sync_disabled:
                        logger.warning("Wallet: claves API inválidas (-2014/-2015). Deshabilito sync de wallet.")
                    _wallet_sync_disabled = True
                else:
                    logger.warning(f'Wallet: error en sincronización: {e}')
                    time.sleep(backoff)
                    backoff = min(backoff * 2, max_backoff)
                    continue
        time.sleep(1)


if __name__ == '__main__':
    # Registrar handlers de apagado limpio
    signal.signal(signal.SIGINT, _shutdown_handler)
    signal.signal(signal.SIGTERM, _shutdown_handler)
    atexit.register(_shutdown_handler)

    logger.info('Arrancando bot legacy express')
    load_state()

    # Validar símbolo antes de continuar
    try:
        from alpha_bot.cfg.validate import check_symbol, check_min_notional
        check_symbol(config["symbol"])
        check_min_notional(config["symbol"])
    except Exception as e:
        logger.error(f'Validación de config falló: {e}')
        logger.error('Abortando inicio del bot.')
        sys.exit(1)

    # Manejo de errores de conexión a API
    try:
        acct = be.get_account()
        state_manager.update_wallet_from_account(acct)
        logger.info('Wallet sincronizada desde la API')
    except Exception as e:
        logger.warning(f'No se pudo conectar a la API: {e}')
        logger.info('Bot iniciado en modo desconectado. Usá comandos para conectar.')
        # Initialize with empty wallet state
        state_manager.reset_paper_wallet()

    # Reconciliar órdenes abiertas con la API al inicio
    try:
        from order_manager import reconcile_open_orders
        reconcile_open_orders(config["symbol"])
    except Exception as e:
        logger.warning(f'No se pudo reconciliar órdenes: {e}')

    display_status()   # ← print inicial de status al arrancar

    # Lanzar hilos
    # Nuevo: FSM runner simple (evalúa OCOs cada 1s con el cache)
    from fsm_runner import start as start_fsm
    start_fsm()
    
    # Legacy: main_trading_loop (incluye sync de órdenes cada 5s)
    # Mantener activo para sync de órdenes, pero el FSM ahora corre en fsm_runner
    threading.Thread(target=main_trading_loop,  daemon=True, name="TradingLoop").start()
    
    if HEADLESS or NO_STDIN:
        logger.info("Modo headless: no se inicia la consola interactiva.")
    else:
        threading.Thread(target=console_interface, daemon=True, name="ConsoleInterface").start()
    
    threading.Thread(target=wallet_sync_loop,  daemon=True, name="WalletSync").start()
    threading.Thread(target=price_loop,        daemon=True, name="PriceManager").start()
    threading.Thread(target=scheduled_loop,    daemon=True, name="Scheduler").start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        # El handler _shutdown_handler ya se encarga
        pass
