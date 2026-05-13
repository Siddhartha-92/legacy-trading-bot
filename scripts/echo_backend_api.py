#!/usr/bin/env python
"""
Script de diagnóstico rápido para verificar exports del backend.
"""
import os
os.environ["ALPHA_ENV"] = "paper"

import alpha_bot.adapters.backend as be
import inspect

print("=" * 70)
print("DIAGNOSTICO: Backend API")
print("=" * 70)
print()

print(f"backend_file= {be.__file__}")
print()

all_exports = getattr(be, "__all__", None)
print(f"__all__= {all_exports}")
print()

print("Verificando exports requeridos:")
print("-" * 70)

names = [
    "get_price",
    "place_limit_buy",
    "cancel_order",
    "get_order",
    "send_market_sell",
    "get_klines",
    "get_account_balances",
    "get_key_fingerprint",
    "get_symbol_filters"
]

missing = []
for n in names:
    status = "OK" if hasattr(be, n) else "MISSING"
    print(f"{n:25} {status}")
    if status == "MISSING":
        missing.append(n)

print()
print("=" * 70)

if missing:
    print(f"[FAIL] Faltan exports: {missing}")
    exit(1)
else:
    print("[OK] Todos los exports requeridos están presentes")
    exit(0)



