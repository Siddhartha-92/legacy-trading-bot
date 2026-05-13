#!/usr/bin/env python3
# File: scheduler.py

import os
import time

import state_manager
from config import config
from order_manager import create_oc, create_oc_oco
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL = config.get("check_interval", 3)

def scheduled_loop():
    """
    Hilo que corre en background y cada CHECK_INTERVAL segundos:
      1) dispara las OCO “when balance”
      2) dispara las OC programadas (buy-stop limit)
      3) dispara las OC+OCO programadas (buy-stop + trailing)
    """
    # Depura colas al arrancar
    with state_manager.state_lock:
        state_manager.pending_orders[:] = [
            o for o in state_manager.pending_orders
            if isinstance(o, dict) and 'limit_price' in o and 'usdt_amount' in o
        ]
        state_manager.pending_ocos[:] = [
            o for o in state_manager.pending_ocos
            if isinstance(o, dict) and all(k in o for k in ('limit_price','usdt_amount','trailing_pct','fixed_sl'))
        ]
        state_manager.save_state()

    backoff = 30
    max_backoff = 600
    while True:
        # 1) OCO “when balance”
        try:
            state_manager.process_balance_ocos()
        except Exception as e:
            logger.warning(f"Scheduler balance: error {e}")
            time.sleep(backoff)
            backoff = min(backoff * 2, max_backoff)
            continue

        # 2) OC buy-stop limit programadas
        try:
            price = state_manager.current_price
            if price is not None:
                for po in list(state_manager.pending_orders):
                    if price >= po["limit_price"]:
                        create_oc(po["limit_price"], po["usdt_amount"])
                        state_manager.pending_orders.remove(po)
                state_manager.save_state()
        except Exception as e:
            logger.warning(f"Scheduler OC: error {e}")
            time.sleep(backoff)
            backoff = min(backoff * 2, max_backoff)
            continue

        # 3) OC+OCO programadas
        try:
            price = state_manager.current_price
            if price is not None:
                for po in list(state_manager.pending_ocos):
                    if price >= po["limit_price"]:
                        create_oc_oco(
                            po["limit_price"],
                            po["usdt_amount"],
                            po["trailing_pct"],
                            po["fixed_sl"],
                            po.get("activation_price")
                        )
                        state_manager.pending_ocos.remove(po)
                state_manager.save_state()
        except Exception as e:
            logger.warning(f"Scheduler OCO: error {e}")
            time.sleep(backoff)
            backoff = min(backoff * 2, max_backoff)
            continue

        backoff = 30
        time.sleep(CHECK_INTERVAL)
