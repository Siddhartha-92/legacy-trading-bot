# display_manager.py

import os
import state_manager
from alpha_bot.adapters import backend as be
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)
from utils import fmt_float
import time
from alpha_bot.adapters.backend import BACKEND

def _mode_label() -> str:
    if os.getenv("BACKEND", "live") == "paper":
        return "PAPER"
    if os.getenv("BINANCE_TESTNET", "0") == "1":
        return "TESTNET"
    return "LIVE"

def _get_console_price(symbol: str) -> float | None:
    """
    Precio para mostrar en el header: usa SOLO el cache de state_manager.
    No hace llamadas al backend (polling automático cada 5s actualiza el cache).
    """
    # Usar precio cacheado del state_manager
    if state_manager.current_price is not None:
        return float(state_manager.current_price)
    return None

def display_status():
    from config import config
    symbol = config["symbol"]

    # Solo leer del cache - sin side effects (sync se hace en background)
    price = _get_console_price(symbol)
    if price is None:
        logger.warning("No hay precio cacheado disponible.")
        return

    with state_manager.state_lock:
        print("=" * 120)
        # Header con fuentes de datos
        data_source = os.getenv("DATA_SOURCE", "testnet").lower()
        print(f"DATA: {data_source} | ORDERS: {BACKEND.upper()} | LINK/USDT: {price:.2f}")
        usdt_bloq = max(0.0, float(getattr(state_manager, 'usdt_blocked', state_manager.wallet_locked_usdt)))
        print(
            f"USDT: disp {state_manager.wallet_usdt:.2f} | "
            f"bloq {usdt_bloq:.2f}"
        )
        link_bloq = max(0.0, float(getattr(state_manager, 'link_blocked', state_manager.wallet_locked_link)))
        print(
            f"LINK: disp {fmt_float(state_manager.wallet_link, 2)} | "
            f"bloq {fmt_float(link_bloq, 2)}"
        )
        if hasattr(state_manager, "wallet_bnb"):
            print(f"BNB:  disp {fmt_float(state_manager.wallet_bnb, 6)}")
        print("-" * 120)

        # ------------------ Órdenes OC (NEW + FILLED) ------------------
        print("Órdenes OC:")
        ocs = list(state_manager.orders)  # snapshot
        if not ocs:
            print("  (sin órdenes registradas)")
        else:
            # NEW
            open_ocs = [o for o in ocs if (o.get('status') or '').upper() == 'NEW']
            if open_ocs:
                hdr = f"{'ID':<4} {'BinID':<14} {'St':<6} {'Res':<3} {'Limit':<9} {'USDT':<10} {'LINK':<10} {'Created':<19}"
                print(hdr); print("-" * len(hdr))
                for o in open_ocs:
                    res = 'Y' if o.get('reserved_for_oco') else '-'
                    print(f"{str(o.get('internal_id','')):<4} "
                          f"{str(o.get('binance_id','-')):<14} "
                          f"{(o.get('status') or ''):<6} "
                          f"{res:<3} "
                          f"{float(o.get('limit_price') or 0):<9.2f} "
                          f"{float(o.get('usdt_invest') or 0):<10.2f} "
                          f"{float(o.get('quantity') or 0):<10.4f} "
                          f"{o.get('created_at',''):<19}")
            else:
                print("  (sin órdenes NEW)")

            # FILLED (recientes)
            filled_ocs = [o for o in ocs if (o.get('status') or '').upper() == 'FILLED']
            if filled_ocs:
                print("\nÓrdenes OC FILLED:")
                hdrf = f"{'ID':<4} {'BinID':<14} {'Limit':<9} {'USDT':<10} {'LINK':<10} {'FilledAt':<19}"
                print(hdrf); print("-" * len(hdrf))
                for o in filled_ocs[-10:]:  # muestra hasta 10 últimas
                    print(f"{str(o.get('internal_id','')):<4} "
                          f"{str(o.get('binance_id','-')):<14} "
                          f"{float(o.get('limit_price') or 0):<9.2f} "
                          f"{float(o.get('usdt_invest') or 0):<10.2f} "
                          f"{float(o.get('quantity') or 0):<10.4f} "
                          f"{(o.get('filled_at') or ''):<19}")
        # ----------------------------------------------------------------

        # OCO / Trailing
        print("\nOCO / Trailing Stops:")
        if state_manager.trailing_stops:
            hdr2 = (
                f"{'ID':<4} {'Src':<10} {'St':<8} {'Trail':<5} "
                f"{'T%':<5} {'TrailSL':<8} {'Actv':<7} {'SL':<7} {'High':<7} "
                f"{'Qty':<8} {'ExecBy':<10} {'ExecAt':<19} {'USDT':<10}"
            )
            print(hdr2)
            print("-" * len(hdr2))
            for oid, ts in state_manager.trailing_stops.items():
                src = ts.get("source", "")
                st = ts.get("status", "")
                trail = "ON" if ts.get("trailing_active") else "OFF"
                pct = fmt_float(ts.get("trailing_pct"), 2)
                tsl = fmt_float(ts.get("trail_sl"), 2)
                
                # Si activation_price es None y se armó de inmediato, mostrar "—"
                actv_price = ts.get("activation_price")
                if actv_price is None or actv_price == 0 or actv_price == "":
                    actv = "—"
                else:
                    actv = fmt_float(actv_price, 2)
                
                sl = fmt_float(ts.get("fixed_sl"), 2)
                high = fmt_float(ts.get("highest_price"), 2)
                qty = fmt_float(ts.get("quantity"), 4)
                exec_by = ts.get("executed_by", "")
                exec_at = ts.get("executed_at", "")
                usdt = (
                    fmt_float(ts.get("executed_value", 0), 2)
                    if (ts.get("status") or "").lower() == "executed"
                    else ""
                )
                print(
                    f"{oid:<4} {src:<10} {st:<8} {trail:<5} "
                    f"{pct:<5} {tsl:<8} {actv:<7} {sl:<7} {high:<7} "
                    f"{qty:<8} {exec_by:<10} {exec_at:<19} {usdt:<10}"
                )
        else:
            print("  (sin OCO activas)")

        # Programadas
        if state_manager.pending_orders:
            print("\nOC Programadas:")
            for p in state_manager.pending_orders:
                print(
                    f"  • Limit {fmt_float(p['limit_price'], 2)} – "
                    f"USDT {fmt_float(p['usdt_amount'], 2)}"
                )

        if state_manager.pending_ocos:
            print("\nOC+OCO Programadas:")
            for p in state_manager.pending_ocos:
                actv = fmt_float(p.get("activation_price"), 2) if p.get("activation_price") else "—"
                print(
                    f"  • Limit {fmt_float(p['limit_price'], 2)} – "
                    f"USDT {fmt_float(p['usdt_amount'], 2)} – "
                    f"Trail {fmt_float(p['trailing_pct'], 2)}% – "
                    f"SL {fmt_float(p['fixed_sl'], 2)} – "
                    f"Actv {actv}"
                )

        if getattr(state_manager, "pending_balance_ocos", None):
            print("\nOCO cuando balance suficiente:")
            for p in state_manager.pending_balance_ocos:
                print(
                    f"  • Qty LINK {fmt_float(p['cantidad_link'], 4)} – "
                    f"Trail {fmt_float(p['trailing_pct'], 2)}% – "
                    f"SL {fmt_float(p['fixed_sl'], 2)} – "
                    f"Actv {fmt_float(p['activation_price'], 2)}"
                )

        print("=" * 120)
