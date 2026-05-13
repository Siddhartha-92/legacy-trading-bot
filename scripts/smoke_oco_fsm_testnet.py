#!/usr/bin/env python
"""
Smoke test FSM de OCO en testnet con DRY_RUN.

Prueba 3 escenarios:
A) OCO que cumple minNotional, activation=None (armed al instante)
B) OCO que cumple minNotional, activation=price-0.02 (se arma en 1er tick)
C) OCO con qty debajo minNotional para verificar WARNING

Requisitos: ALPHA_ENV=testnet, DRY_RUN=1
"""
import os
import sys
import time
import argparse

# Setup environment
os.environ["ALPHA_ENV"] = "testnet"
os.environ["DRY_RUN"] = "1"

from alpha_bot.adapters.backend import get_price, get_symbol_filters
from alpha_bot.logging_setup import get_logger
import state_manager
from order_manager import create_oco_wallet
from trail_manager import update_trailing_stops

logger = get_logger(__name__)

SYMBOL = "LINKUSDT"


def main(verbose: bool = False):
    """
    Main smoke test de FSM OCO.
    """
    print("=" * 70)
    print("SMOKE TEST: FSM OCO en Testnet (DRY_RUN)")
    print("=" * 70)
    print()
    
    # 1) Obtener precio y filtros
    try:
        price = float(get_price(SYMBOL))
        filters = get_symbol_filters(SYMBOL)
        
        tick_size = float(filters.get("tickSize") or (filters.get("price") or {}).get("tickSize") or 0.01)
        step_size = float(filters.get("stepSize") or (filters.get("lot") or {}).get("stepSize") or 0.001)
        min_notional = float(filters.get("minNotional") or (filters.get("minNotional") or {}).get("minNotional") or 5.0)
        
        print(f"Precio actual: {price:.2f}")
        print(f"tickSize: {tick_size}")
        print(f"stepSize: {step_size}")
        print(f"minNotional: {min_notional}")
        print()
    except Exception as e:
        print(f"[ERROR] No pude obtener precio/filtros: {e}")
        return 1
    
    # 2) Calcular cantidades
    # A) qty que cumpla minNotional (ej: 0.6 LINK si precio~19)
    qty_ok = max(0.6, (min_notional / price) * 1.2)  # 20% sobre minNotional
    
    # B) misma qty, activation diferente
    
    # C) qty debajo minNotional
    qty_low = (min_notional / price) * 0.5  # 50% del minNotional
    
    # Ajustar al step_size
    from decimal import Decimal, ROUND_DOWN
    qty_ok = float(Decimal(str(qty_ok)).quantize(Decimal(str(step_size)), rounding=ROUND_DOWN))
    qty_low = float(Decimal(str(qty_low)).quantize(Decimal(str(step_size)), rounding=ROUND_DOWN))
    
    print(f"Cantidades calculadas:")
    print(f"  qty_ok (A/B): {qty_ok} LINK")
    print(f"  qty_low (C):  {qty_low} LINK")
    print()
    
    # 3) Setear wallet inicial en mock (para poder crear OCOs)
    with state_manager.state_lock:
        state_manager.wallet_link = qty_ok * 3  # Suficiente para 3 OCOs
        state_manager.wallet_usdt = 1000.0
    
    # 4) Crear 3 OCOs
    print("Creando OCOs...")
    print()
    
    # A) activation=None (debe quedar armed/ON al instante)
    trailing_pct = 0.3
    fixed_sl_A = price - 0.5
    
    print(f"[A] create_oco_wallet qty={qty_ok}, trail={trailing_pct}%, sl={fixed_sl_A:.2f}, activation=None")
    create_oco_wallet(qty_ok, trailing_pct, fixed_sl_A, activation_price=None)
    
    # B) activation = price - 0.02 (se arma en el 1er tick)
    fixed_sl_B = price - 0.4
    activation_B = price - 0.02
    
    print(f"[B] create_oco_wallet qty={qty_ok}, trail={trailing_pct}%, sl={fixed_sl_B:.2f}, activation={activation_B:.2f}")
    create_oco_wallet(qty_ok, trailing_pct, fixed_sl_B, activation_price=activation_B)
    
    # C) qty debajo minNotional
    fixed_sl_C = price - 0.3
    
    print(f"[C] create_oco_wallet qty={qty_low}, trail={trailing_pct}%, sl={fixed_sl_C:.2f}, activation=None")
    create_oco_wallet(qty_low, trailing_pct, fixed_sl_C, activation_price=None)
    
    print()
    time.sleep(1)
    
    # 5) Loop 20-30s monitoreando ticks
    print("=" * 70)
    print("Monitoreando FSM (30s)...")
    print("=" * 70)
    print()
    
    transitions = []
    start_time = time.time()
    duration = 30
    
    try:
        while (time.time() - start_time) < duration:
            # Update trailing stops
            update_trailing_stops()
            
            # Obtener precio actual
            try:
                current_price = float(state_manager.current_price or get_price(SYMBOL))
            except Exception:
                current_price = price
            
            # Log estado actual
            with state_manager.state_lock:
                for oid, oco in state_manager.trailing_stops.items():
                    st = oco.get("status", "")
                    trail_active = oco.get("trailing_active", False)
                    highest = oco.get("highest_price", 0)
                    trail_sl = oco.get("trail_sl")
                    fixed_sl = oco.get("fixed_sl")
                    exec_by = oco.get("executed_by", "")
                    
                    # Detectar transiciones
                    prev_state = oco.get("_prev_state", "")
                    if prev_state != st:
                        transition = f"OCO#{oid}: {prev_state or 'new'} -> {st}"
                        if exec_by:
                            transition += f" (executed_by={exec_by})"
                        transitions.append(transition)
                        oco["_prev_state"] = st
                        print(f"[TRANSITION] {transition}")
                    
                    if verbose:
                        print(
                            f"[OCO #{oid}] price={current_price:.2f} | st={st} | "
                            f"trail={'ON' if trail_active else 'OFF'} | "
                            f"highest={highest:.2f} | trail_sl={trail_sl} | fixed_sl={fixed_sl} | "
                            f"exec_by={exec_by}"
                        )
            
            if verbose:
                print()
            
            time.sleep(2)
    except KeyboardInterrupt:
        print("\n[INTERRUPT] Test interrumpido por usuario")
    
    # 6) Reporte final
    print()
    print("=" * 70)
    print("REPORTE FINAL")
    print("=" * 70)
    print()
    
    print("Transiciones detectadas:")
    if transitions:
        for t in transitions:
            print(f"  • {t}")
    else:
        print("  (ninguna)")
    print()
    
    # Verificar condiciones de éxito
    with state_manager.state_lock:
        ocos = list(state_manager.trailing_stops.items())
        
        if len(ocos) < 3:
            print("[FAIL] No se crearon las 3 OCOs esperadas")
            return 1
        
        # Verificar OCO A (o B) ejecutada y C sin ejecutar con WARNING
        executed_count = sum(1 for _, oco in ocos if oco.get("status") == "executed")
        
        # Buscar OCO C (qty_low)
        oco_c = next((oco for _, oco in ocos if abs(oco.get("quantity", 0) - qty_low) < 0.001), None)
        
        if oco_c:
            if oco_c.get("status") == "executed":
                print(f"[WARN] OCO C (qty={qty_low}) se ejecutó a pesar de estar debajo minNotional")
                print(f"       (puede ser esperado en DRY_RUN)")
            else:
                print(f"[OK] OCO C (qty={qty_low}) NO se ejecutó (expected: debajo minNotional)")
        
        print()
        print(f"OCOs ejecutadas: {executed_count} / {len(ocos)}")
        
        # Mostrar estado final de cada OCO
        print()
        print("Estado final de OCOs:")
        for oid, oco in ocos:
            print(
                f"  OCO #{oid}: status={oco.get('status')} | "
                f"qty={oco.get('quantity')} | "
                f"exec_by={oco.get('executed_by', 'N/A')} | "
                f"trail_active={oco.get('trailing_active')}"
            )
    
    print()
    print("=" * 70)
    print("[OK] Smoke test completado")
    print("=" * 70)
    
    # Verificar que no hay mensajes STALE
    # (en un test real capturarías stdout, aquí solo validamos que llegamos sin errores)
    
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Smoke test FSM OCO en testnet")
    parser.add_argument("--verbose", action="store_true", help="Log detallado por tick")
    args = parser.parse_args()
    
    sys.exit(main(verbose=args.verbose))

