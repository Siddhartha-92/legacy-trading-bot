# File: trail_manager.py

import os
import time
from decimal import ROUND_DOWN, Decimal

import state_manager

_sync_orders_disabled = False
# Usar backend unificado
from alpha_bot.adapters.backend import (
    cancel_order,
    get_klines,
    get_order,
    get_symbol_filters,
    send_market_sell,
    get_price as _get_price,
)
from config import config
from display_manager import display_status
from order_manager import create_oco_filled
from state_manager import (
    save_state,
    state_lock,
    trailing_stops,
)
from utils import calculate_fill_info, current_timestamp, log_info
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

FALLBACK_TIMEOUT = config.get('fallback_timeout', 10)
CHECK_INTERVAL   = config.get('trailing_interval', 5)
SYMBOL           = config['symbol']


# ─── Helpers para detección de cruce con velas ───────────────────────────────

def _crossed_up(price: float | None, klines: list, level: float) -> bool:
    """
    Cruza hacia arriba: precio actual o algún HIGH de las últimas velas >= level.
    Usado para activación de OCOs pending.
    """
    if price is not None:
        try:
            if float(price) >= level:  # >= (no estricto)
                return True
        except Exception:
            pass
    if klines:
        # índice 2 = HIGH en kline estándar (open,high,low,close,...)
        try:
            return any(float(k[2]) >= level for k in klines[-5:])
        except Exception:
            pass
    return False


def _crossed_down(price: float | None, klines: list, level: float) -> bool:
    """
    Cruza hacia abajo: precio actual o algún LOW de las últimas velas <= level.
    Usado para SL y trailing SL.
    """
    if price is not None:
        try:
            if float(price) <= level:
                return True
        except Exception:
            pass
    if klines:
        # índice 3 = LOW
        try:
            return any(float(k[3]) <= level for k in klines[-5:])
        except Exception:
            pass
    return False


# ─── Stubs de consola (experimental) ─────────────────────────────────────────

def protect_sl(internal_id: int, shift_price: float, new_sl: float):
    """protect_sl <internal_id> <shift_price> <new_sl>"""
    logger.info(f"protect_sl id={internal_id}, shift={shift_price}, nuevo SL={new_sl}")
    save_state()

def enable_rebound_sl(internal_id: int, rebound_pct: float, break_even_buffer: float):
    """enable_rebound_sl <internal_id> <rebound_pct> <break_even_buffer>"""
    logger.info(f"enable_rebound_sl id={internal_id}, rebound%={rebound_pct}, buffer={break_even_buffer}")
    save_state()


# ─── Lógica principal de trailing + SL ────────────────────────────────────────

def tick_all_ocos(px: float | None = None, kl: list | None = None):
    """
    Tick FSM simplificado: evalúa todas las OCOs con el cache actual.
    
    Args:
        px: Precio actual (default: state_manager.current_price)
        kl: Últimas velas (default: state_manager.last_klines)
    """
    # Usar cache si no se pasa explícitamente
    if px is None:
        px = state_manager.current_price
    if kl is None:
        kl = getattr(state_manager, 'last_klines', []) or []
    
    # Si no hay precio, no podemos evaluar
    if px is None:
        logger.debug("tick_all_ocos: sin precio en cache, omito")
        return
    
    # Filtros
    try:
        filters = get_symbol_filters(SYMBOL)
        tick_size = float(filters.get("tickSize") or (filters.get("price") or {}).get("tickSize") or 0.01)
        step_size = float(filters.get("stepSize") or (filters.get("lot") or {}).get("stepSize") or 0.001)
        min_notional = float(filters.get("minNotional") or (filters.get("minNotional") or {}).get("minNotional") or 5.0)
    except Exception as e:
        logger.warning(f"tick_all_ocos: error get_symbol_filters: {e}")
        tick_size = 0.01
        step_size = 0.001
        min_notional = 5.0
    
    def round_tick(x: float) -> float:
        q = Decimal(str(x)).quantize(Decimal(str(tick_size)), rounding=ROUND_DOWN)
        return float(q)
    
    def adjust_qty(q: float) -> float:
        d = Decimal(str(q)).quantize(Decimal(str(step_size)), rounding=ROUND_DOWN)
        return float(d)
    
    DRY_RUN = os.getenv("DRY_RUN", "0") == "1"
    executed_any = False
    
    with state_lock:
        for oid, oco in list(trailing_stops.items()):
            st = (oco.get("status") or "").lower()
            if st == "executed":
                continue
            
            qty = float(oco.get("quantity") or 0.0)
            if qty <= 0:
                continue
            
            q = adjust_qty(qty)
            if q <= 0:
                continue
            
            trail_pct = float(oco.get("trailing_pct") or 0.0)
            sl_price = oco.get("fixed_sl")
            actv_price = oco.get("activation_price")
            highest = float(oco.get("highest_price") or 0.0)
            trailing_active = oco.get("trailing_active", False)
            
            # a) Fixed SL SIEMPRE activo
            if sl_price is not None and _crossed_down(px, kl, float(sl_price)):
                notional = px * q
                if notional < min_notional and not DRY_RUN:
                    logger.warning(f"[OCO #{oid}] notional {notional:.2f} < minNotional {min_notional:.2f}")
                    continue
                
                # Ejecutar
                try:
                    if DRY_RUN:
                        logger.warning(f"[OCO #{oid}] DRY_RUN: simulo ejecución SL @ {px:.2f}")
                    else:
                        send_market_sell(SYMBOL, q, client_order_id=f"OCO-{oid}-SL")
                except Exception as e:
                    logger.error(f"[OCO #{oid}] Error MARKET SELL (SL): {e}")
                    continue
                
                try:
                    state_manager.release_link(q)
                    state_manager.recalc_link_blocked_from_open_ocos()
                except Exception:
                    pass
                
                oco["status"] = "executed"
                oco["executed_by"] = "SL"
                oco["executed_at"] = current_timestamp()
                oco["executed_value"] = px * q
                executed_any = True
                logger.info(f"[OCO #{oid}] EJECUTADA por SL @ {px:.2f} | qty={q} | value={oco['executed_value']:.2f}")
                continue
            
            # b) Transición pending -> armed
            if st == "pending":
                should_arm = False
                if actv_price in (None, "", 0):
                    should_arm = True
                elif _crossed_up(px, kl, float(actv_price)):
                    should_arm = True
                
                if should_arm:
                    # highest = max entre precio y highs de velas
                    highest = px if px else 0.0
                    if kl:
                        try:
                            highs = [float(k[2]) for k in kl[-5:]]
                            highest = max(highest, *highs)
                        except Exception:
                            pass
                    
                    oco["status"] = "armed"
                    oco["trailing_active"] = True
                    oco["highest_price"] = highest
                    
                    if trail_pct > 0.0 and highest > 0:
                        trail_sl = round_tick(highest * (1.0 - trail_pct / 100.0))
                        oco["trail_sl"] = trail_sl
                    else:
                        oco["trail_sl"] = None
                    
                    logger.info(f"[OCO #{oid}] ARMED @ {px:.2f} | highest={highest:.2f} | trail_sl={oco.get('trail_sl')}")
                    trailing_active = True
                    continue
                else:
                    # Diagnóstico: por qué sigue pending
                    high5 = []
                    if kl:
                        try:
                            high5 = [float(k[2]) for k in kl[-5:]]
                        except Exception:
                            pass
                    logger.debug(
                        f"[OCO #{oid}] sigue PENDING | price={px if px else -1:.4f} | "
                        f"high5={high5} | actv={float(actv_price):.4f}"
                    )
                    continue
            
            # c) Trailing: actualizar highest y evaluar trail_sl
            if trailing_active and st == "armed":
                # Actualizar highest si precio sube
                if px > highest:
                    oco["highest_price"] = px
                    highest = px
                
                # Recalcular trail_sl
                trail_sl = None
                if trail_pct > 0.0 and highest > 0.0:
                    trail_sl = round_tick(highest * (1.0 - trail_pct / 100.0))
                    oco["trail_sl"] = trail_sl
                
                # Evaluar trail_sl
                if trail_sl is not None and _crossed_down(px, kl, trail_sl):
                    notional = px * q
                    if notional < min_notional and not DRY_RUN:
                        logger.warning(f"[OCO #{oid}] notional {notional:.2f} < minNotional {min_notional:.2f}")
                        continue
                    
                    # Ejecutar
                    try:
                        if DRY_RUN:
                            logger.warning(f"[OCO #{oid}] DRY_RUN: simulo ejecución TRAIL @ {px:.2f}")
                        else:
                            send_market_sell(SYMBOL, q, client_order_id=f"OCO-{oid}-TRAIL")
                    except Exception as e:
                        logger.error(f"[OCO #{oid}] Error MARKET SELL (TRAIL): {e}")
                        continue
                    
                    try:
                        state_manager.release_link(q)
                        state_manager.recalc_link_blocked_from_open_ocos()
                    except Exception:
                        pass
                    
                    oco["status"] = "executed"
                    oco["executed_by"] = "TRAIL"
                    oco["executed_at"] = current_timestamp()
                    oco["executed_value"] = px * q
                    executed_any = True
                    logger.info(f"[OCO #{oid}] EJECUTADA por TRAIL @ {px:.2f} | highest={highest:.2f} | value={oco['executed_value']:.2f}")
    
    save_state()
    if executed_any:
        display_status()


def update_trailing_stops():
    """
    Wrapper legacy: llama a tick_all_ocos() para compatibilidad.
    Usar tick_all_ocos() directamente en código nuevo.
    """
    tick_all_ocos()
    try:
        px = state_manager.current_price
        if px is not None:
            state_manager.tick_trailing(px)
    except Exception:
        pass


def main_trading_loop():
    """
    Hilo principal de trading: cada CHECK_INTERVAL s
    recorre las OC para detectar fills y dispara trailing.
    """
    global _sync_orders_disabled
    HEADLESS = os.getenv("HEADLESS", "0") == "1"
    backoff = 30
    max_backoff = 600
    while True:
        if _sync_orders_disabled:
            time.sleep(5); continue
        try:
            # 1) Sincronizamos órdenes: NEW → FILLED / CANCELED
            state_manager.sync_orders()

            # 2) Disparamos las OCO “on fill”
            with state_manager.state_lock:
                for o in list(state_manager.orders):
                    # si ya llenó y tenía params oco_on_fill
                    if o.get("status") == "FILLED" and "oco_on_fill" in o:
                        params = o.pop("oco_on_fill")
                        create_oco_filled(
                            o["internal_id"],
                            params["trailing_pct"],
                            params["fixed_sl"],
                            params.get("activation_price")
                        )
                # guardamos tras haber eliminado los oco_on_fill y añadido OCOs
                state_manager.save_state()

            # 3) Ahora actualizamos los trailing stops pendientes
            update_trailing_stops()

        except Exception as e:
            msg = str(e)
            if "-2014" in msg or "-2015" in msg:
                if not _sync_orders_disabled:
                    logger.warning("TradingLoop: claves API inválidas (-2014/-2015). Deshabilito sync de órdenes.")
                _sync_orders_disabled = True
            else:
                logger.warning(f"TradingLoop: error en ciclo de trailing: {e}")
                # Backoff exponencial en errores generales
                time.sleep(backoff)
                backoff = min(backoff * 2, max_backoff)
                continue

        # 4) Esperamos antes de la siguiente iteración (reset backoff al éxito)
        backoff = 30
        time.sleep(CHECK_INTERVAL)
