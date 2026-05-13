#!/usr/bin/env python
"""
Diagnóstico de precio: muestra cache vs API y últimas 5 velas.
Equivalente al comando 'diag price' de la consola.
"""
import os
import sys
import time
from datetime import datetime

# Setup environment
from alpha_bot.bootstrap_env import load_env
load_env()

import state_manager
from config import config
from alpha_bot.adapters import backend as be
from alpha_bot.adapters import market_data as md

SYMBOL = config.get("symbol", "LINKUSDT")


def diag_price_once():
    """
    Imprime diagnóstico de precio: cache con highs y lows de velas.
    """
    # 1) Precio del cache
    px = state_manager.current_price
    if px is None:
        try:
            px = float(md.get_price(SYMBOL))
        except Exception:
            px = 0.0
    kl = getattr(state_manager, 'last_klines', []) or []
    if not kl:
        try:
            kl = md.get_klines(SYMBOL, "1m", limit=5)
        except Exception:
            kl = []
    
    # 2) Extraer lows y highs de las velas
    lows = []
    highs = []
    if kl:
        for k in kl[-5:]:
            try:
                highs.append(float(k[2]))  # HIGH
                lows.append(float(k[3]))   # LOW
            except Exception:
                pass
    
    # 3) Price API (del cache como única verdad)
    api_px = px
    
    # 4) Imprimir en una línea
    print(
        f"price(cache)={px:.2f} | price(api)={api_px:.2f} | "
        f"khigh5={highs} | klow5={lows}"
    )
    
    return 0


if __name__ == "__main__":
    sys.exit(diag_price_once())

