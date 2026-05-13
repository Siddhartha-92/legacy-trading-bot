# File: order_manager.py
"""
Gestión de órdenes OC/OCO y scheduling.
Cada función corresponde a un comando del help y acaba guardando estado.
"""

import logging
import time
from decimal import ROUND_DOWN, Decimal

import state_manager
from alpha_bot.adapters.backend import (
    BACKEND as SELECTED_BACKEND,
)
from alpha_bot.adapters.backend import (
    cancel_order,
    get_account,
    get_order,
    get_link_price,
    get_symbol_filters,
    send_limit_buy,
)
from alpha_bot.runtime.legacy_bridge import build_oco_from_prices
from config import config
from display_manager import display_status
from state_manager import (
    order_id_counter,
    orders,
    pending_ocos,
    pending_orders,
    save_state,
    schedule_order,
    state_lock,
    trailing_stops,
    update_wallet_from_binance,
)
from utils import current_timestamp, make_client_order_id, monotonic_suffix
from alpha_bot.logging_setup import get_logger
from alpha_bot.adapters.formatters import (
    quantize_price,
    quantize_qty,
    ensure_min_notional,
)
SYMBOL = config["symbol"]

logging.getLogger(__name__).info("[order_manager] usando backend a través de alpha_bot.adapters.backend")
logging.getLogger(__name__).info(f"[order_manager] BACKEND={SELECTED_BACKEND}")
logger = get_logger(__name__)


def _gen_client_order_id(symbol: str, side: str, price: float, qty: float) -> str:
    """Genera clientOrderId determinístico para idempotencia."""
    seed = f"{price:.8f}-{qty:.8f}"
    return make_client_order_id(strategy="OC", symbol=symbol, side=side, seed=seed)


TRANSIENT_ERROR_SUBSTRINGS = (
    "timeout",
    "connection error",
    "temporarily unavailable",
    "econnreset",
    "etimedout",
    "502",
    "503",
    "504",
)


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(sub in msg for sub in TRANSIENT_ERROR_SUBSTRINGS)


def _is_duplicate_client_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "clientorderid" in msg and "already exists" in msg


def create_oco_wallet_internal(
    cantidad_link: float, trailing_pct: float, fixed_sl: float, activation_price: float = None
):
    """
    (Internal) Crea la OCO/trailing stop con LINK ya bloqueado por create_oco_wallet().
    No vuelve a agendar nada, sólo registra en trailing_stops.
    
    FSM inicial:
    - Si activation_price es None => status="armed", trailing_active=True (se arma al instante)
    - Si activation_price existe => status="pending", trailing_active=False (se armará cuando precio >= activation)
    """
    import state_manager  # <— importa el módulo, no los nombres sueltos
    from decimal import Decimal, ROUND_DOWN

    with state_manager.state_lock:
        internal_id = state_manager.order_id_counter
        state_manager.order_id_counter += 1

        # Precio actual del cache (más confiable que get_link_price que puede hacer I/O)
        px = state_manager.current_price
        kl = getattr(state_manager, 'last_klines', []) or []
        
        # Si no hay precio en cache, fallback a API
        if px is None:
            px = get_link_price()
        
        entry_price = px

        # FSM inicial: armar inmediato si no hay activation
        if activation_price is None or activation_price == 0 or activation_price == "":
            status = "armed"
            trailing_active = True
            
            # highest = max entre precio actual y highs de velas
            highest_price = px
            if kl:
                try:
                    highs = [float(k[2]) for k in kl[-5:]]
                    highest_price = max(highest_price, *highs)
                except Exception:
                    pass
            
            # Calcular trail_sl inicial
            try:
                filters = get_symbol_filters()
                tick_size = float(filters.get("tickSize") or (filters.get("price") or {}).get("tickSize") or 0.01)
                trail_sl = float(
                    Decimal(str(highest_price * (1.0 - trailing_pct / 100.0)))
                    .quantize(Decimal(str(tick_size)), rounding=ROUND_DOWN)
                )
            except Exception:
                trail_sl = highest_price * (1.0 - trailing_pct / 100.0)
        else:
            status = "pending"
            trailing_active = False
            highest_price = 0.0
            trail_sl = None

        state_manager.trailing_stops[internal_id] = {
            "source": "wallet",
            "internal_id": internal_id,
            "entry_price": entry_price,
            "quantity": cantidad_link,
            "trailing_pct": trailing_pct,
            "fixed_sl": fixed_sl,
            "activation_price": activation_price,
            "highest_price": highest_price,
            "trailing_active": trailing_active,
            "trail_sl": trail_sl,
            "status": status,
        }
        
        logger.info(
            f"[OCO #{internal_id}] Creada con status={status} | "
            f"qty={cantidad_link} | trail_pct={trailing_pct}% | fixed_sl={fixed_sl} | "
            f"activation={activation_price if activation_price else 'instant'}"
        )

    state_manager.save_state()
    print(
        f"OCO Wallet#{internal_id} creada: qty={cantidad_link} LINK, trail%={trailing_pct}, SL@{fixed_sl}, Actv@{activation_price}"
    )


def make_oco(side: str, qty: float, entry: float, take_profit: float, stop_loss: float):
    """
    Devuelve un dict con 'tp' y 'sl' (determinístico) listo para mapear a tu exchange/broker.
    Ejemplo de uso:
        oco = make_oco("long", 1.0, 100.0, 110.0, 95.0)
        # tp = oco["tp"]; sl = oco["sl"]
        # luego llamás a tus funciones actuales de envío con esos datos.
    """
    oco = build_oco_from_prices(side=side, qty=qty, entry=entry, tp=take_profit, sl=stop_loss)
    seed = f"{side}|{qty:.8f}|{entry:.8f}|{take_profit:.8f}|{stop_loss:.8f}"
    client_id = make_client_order_id(strategy="OCO", symbol=SYMBOL, side=side, seed=seed)
    tp = dict(oco.get("tp", {}))
    sl = dict(oco.get("sl", {}))
    if tp:
        tp["client_order_id"] = client_id
    if sl:
        sl["client_order_id"] = client_id
    oco["tp"] = tp
    oco["sl"] = sl
    return oco


def create_oc(limit_price: float, usdt_amount: float):
    """create_oc <limit_price> <usdt_amount>"""
    # 1) Formateo robusto según filtros
    p_q = quantize_price(SYMBOL, limit_price)
    raw_qty = usdt_amount / p_q if p_q > 0 else 0.0
    q_q = quantize_qty(SYMBOL, raw_qty)
    q_q = ensure_min_notional(SYMBOL, p_q, q_q)
    if q_q <= 0:
        raise ValueError("Cantidad resultante inválida tras formateo")
    if abs(raw_qty - q_q) > 1e-12:
        logger.info(f"create_oc: cantidad {raw_qty} -> {q_q}")

    # 2) clientOrderId determinístico
    client_order_id = _gen_client_order_id(SYMBOL, "BUY", p_q, q_q)

    # 3) Guardas de seguridad
    from alpha_bot.cfg.validate import safety_check_limits
    notional = p_q * q_q
    safety_check_limits(SYMBOL, notional)

    # 4) Enviar LIMIT BUY
    # Reservar USDT antes de enviar; liberar si falla
    import state_manager as sm
    notional = p_q * q_q
    sm.reserve_usdt(notional)

    resp = None
    last_exc: Exception | None = None
    attempts = 0
    duplicate_retry_done = False

    while attempts < 3:
        attempts += 1
        try:
            resp = send_limit_buy(SYMBOL, float(q_q), p_q, client_order_id=client_order_id)
            break
        except Exception as exc:
            last_exc = exc
            if _is_duplicate_client_error(exc):
                existing = None
                try:
                    existing = get_order(SYMBOL, client_order_id=client_order_id)
                    status = (existing or {}).get("status", "")
                    if existing and status and status.upper() != "UNKNOWN":
                        resp = existing
                        break
                except Exception:
                    pass
                if not duplicate_retry_done:
                    client_order_id = f"{client_order_id}_{monotonic_suffix()}"
                    duplicate_retry_done = True
                    continue
                if not existing or (existing.get("status", "").upper() == "UNKNOWN"):
                    resp = {
                        "orderId": -1,
                        "clientOrderId": client_order_id,
                        "symbol": SYMBOL,
                        "status": "NEW",
                        "price": f"{p_q:.8f}",
                        "origQty": f"{float(q_q):.8f}",
                    }
                    break
            if _is_transient_error(exc) and attempts < 3:
                time.sleep(0.2 * (2 ** (attempts - 1)))
                continue
            sm.release_usdt(notional)
            raise

    if resp is None:
        sm.release_usdt(notional)
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("No se pudo crear OC: reintentos agotados")

    bin_id = resp["orderId"]

    # Si llenó de inmediato, liberar USDT reservado
    if (resp.get("status") or "").upper() == "FILLED":
        sm.release_usdt(notional)

    # 3) Registrar internamente
    with state_lock:
        global order_id_counter
        oc_id = order_id_counter
        order_id_counter += 1

        orders.append(
            {
                "internal_id": oc_id,
                "binance_id": bin_id,
                "client_order_id": resp.get("clientOrderId") or client_order_id,
                "status": resp.get("status", "NEW"),
                "limit_price": p_q,
                "usdt_invest": usdt_amount,
                "quantity": float(q_q),
                "created_at": current_timestamp(),
                "filled_at": None,
            }
        )

    save_state()
    logger.info(f"OC#{oc_id} creada: {q_q} LINK @ {p_q} USDT")
    display_status()


def create_oc_oco(
    limit_price: float,
    usdt_amount: float,
    trailing_pct: float,
    fixed_sl: float,
    activation_price: float = None,
):
    """
    create_oc_oco <limit_price> <usdt_amount> <trailing_pct> <fixed_sl> [activation_price]
    1) Envía LIMIT BUY
    2) Registra OC (sin crear OCO aún)
    3) Al fill, el Scheduler / sync_orders deberá invocar el trailing.
    """
    update_wallet_from_binance()

    p_q = quantize_price(SYMBOL, limit_price)
    raw_qty = usdt_amount / p_q if p_q > 0 else 0.0
    q_q = quantize_qty(SYMBOL, raw_qty)
    q_q = ensure_min_notional(SYMBOL, p_q, q_q)

    # clientOrderId determinístico
    client_order_id = _gen_client_order_id(SYMBOL, "BUY", p_q, q_q)

    # Guardas de seguridad
    from alpha_bot.cfg.validate import safety_check_limits
    notional = p_q * q_q
    safety_check_limits(SYMBOL, notional)

    import state_manager as sm
    notional = p_q * q_q
    sm.reserve_usdt(notional)
    try:
        resp = send_limit_buy(SYMBOL, float(q_q), p_q, client_order_id=client_order_id)
    except Exception:
        sm.release_usdt(notional)
        raise
    bin_id = resp["orderId"]

    with state_lock:
        global order_id_counter
        oc_id = order_id_counter
        order_id_counter += 1

        orders.append(
            {
                "internal_id": oc_id,
                "binance_id": bin_id,
                "status": resp.get("status", "NEW"),
                "limit_price": p_q,
                "usdt_invest": usdt_amount,
                "quantity": float(q_q),
                "created_at": current_timestamp(),
                "filled_at": None,

                # 👇👇 Reservada para OCO al fill
                "reserved_for_oco": True,
                "reserved_oco_params": {
                    "trailing_pct": float(trailing_pct),
                    "fixed_sl": float(fixed_sl),
                    "activation_price": float(activation_price) if activation_price is not None else None,
                },
            }
        )
        state_manager.wallet_usdt -= usdt_amount
        state_manager.wallet_locked_usdt += usdt_amount
    o = orders[-1]  # la OC recién creada
    o["reservation"] = {
        "kind": "oco_on_fill",
        "params": {
            "trailing_pct": float(trailing_pct),
            "fixed_sl": float(fixed_sl),
            "activation_price": float(activation_price) if activation_price is not None else None,
        },
    }
    save_state()
    logger.info(f"OC#{oc_id} creada: {q_q} LINK @ {p_q} -> OCO programada al fill.")
    display_status()


def schedule_oc(limit_price: float, usdt_amount: float):
    schedule_order(limit_price, usdt_amount)
    save_state()
    print(f"OC programada: buy-stop {limit_price}, USDT {usdt_amount}")


def schedule_oc_oco(
    limit_price: float,
    usdt_amount: float,
    trailing_pct: float,
    fixed_sl: float,
    activation_price: float | None = None,
):
    """Wrapper que agenda OC+OCO vía state_manager."""
    state_manager.schedule_oc_oco(
        limit_price, usdt_amount, trailing_pct, fixed_sl, activation_price
    )


def create_oco_filled(
    internal_id: int, trailing_pct: float, fixed_sl: float, activation_price: float = None
):
    """
    Crea trailing-stop (OCO) sobre una OC ya FILLED.
    - Si hay varias OC con el mismo internal_id (histórico), prioriza la que esté FILLED.
    - Si ninguna FILLED, intenta la más reciente; si no está FILLED, rechaza.
    - Respeta reserva: si la OC tiene reserved_for_oco=True, no permite otra OCO.
    """
    from state_manager import (
        orders,
        save_state,
        state_lock,
        trailing_stops,
    )

    # Candidatas con ese ID (por si hubo duplicados históricos)
    candidates = [x for x in orders if x.get("internal_id") == internal_id]
    if not candidates:
        logger.warning(f"OC {internal_id} no existe.")
        return

    # 1) Preferir FILLED
    o = next((x for x in reversed(candidates) if x.get("status") == "FILLED"), None)

    # 2) Si no hay FILLED, tomar la más reciente (por created_at) y chequear
    if o is None:
        try:
            candidates_sorted = sorted(
                candidates, key=lambda x: (x.get("created_at") or ""), reverse=True
            )
        except Exception:
            candidates_sorted = candidates
        o = candidates_sorted[0]
        if o.get("status") != "FILLED":
            logger.warning(f"OC {internal_id} no está FILLED.")
            return

    # Reserva
    if o.get("reserved_for_oco") is True:
        logger.warning(f"OC {internal_id} ya tiene OCO reservada (ResOCO=Y). Usá 'edit_oco' o cancelá esa OCO primero.")
        return

    qty = float(o.get("quantity") or 0.0)
    if qty <= 0:
        logger.warning(f"OC {internal_id} no tiene cantidad válida.")
        return
    entry_price = float(o.get("avg_price") or o.get("limit_price") or 0.0)
    if entry_price <= 0:
        logger.warning(f"OC {internal_id}: precio de entrada inválido.")
        return

    with state_lock:
        new_id = state_manager.order_id_counter
        state_manager.order_id_counter += 1

        trailing_stops[new_id] = {
            "source": f"Filled({internal_id})",
            "internal_id": new_id,
            "parent_oc": internal_id,
            "entry_price": entry_price,
            "quantity": qty,
            "trailing_pct": float(trailing_pct),
            "fixed_sl": float(fixed_sl),
            "activation_price": float(activation_price) if activation_price is not None else None,
            "highest_price": entry_price,
            "trailing_active": False,
            "status": "pending",
        }

        # Marcar reserva en la OC elegida
        o["reserved_for_oco"] = True

    save_state()
    # Bloquear LINK por la OCO creada desde FILLED
    try:
        state_manager.reserve_link(qty)
        state_manager.recalc_link_blocked_from_open_ocos()
    except Exception:
        pass
    logger.info(f"OCO#{new_id} creada sobre Filled({internal_id}), qty={qty} LINK, trail%={trailing_pct}, SL@{fixed_sl}, Actv@{activation_price if activation_price is not None else 'N/A'}")
    display_status()


def create_oco_wallet(
    cantidad_link: float, trailing_pct: float, fixed_sl: float, activation_price: float = None
):
    """
    create_oco_wallet <cantidad_link> <trailing_pct> <fixed_sl> [activation_price]
    Crea una OCO/trailing usando LINK de la wallet *en el acto* (sin agendas).
    Bloquea LINK y registra la OCO en `trailing_stops`.
    """
    # IMPORTS tardíos para evitar ciclos
    import state_manager
    from alpha_bot.adapters.backend import get_link_price

    # 1) Tomamos el precio *fuera* del lock para evitar re-entradas/hook durante la sección crítica
    try:
        entry_price = float(get_link_price())
    except Exception:
        entry_price = 0.0

    # 2) Sección crítica: chequear saldo, bloquear LINK y registrar la OCO
    with state_manager.state_lock:
        if cantidad_link > state_manager.wallet_link:
            logger.warning(f"Saldo insuficiente de LINK ({state_manager.wallet_link:.4f}).")
            return

        # Bloquear LINK (helper)
        state_manager.reserve_link(float(cantidad_link))

        # Crear trailing_stop
        internal_id = state_manager.order_id_counter
        state_manager.order_id_counter += 1

        state_manager.trailing_stops[internal_id] = {
            "source": "Wallet",
            "internal_id": internal_id,
            "entry_price": entry_price,
            "quantity": float(cantidad_link),
            "trailing_pct": float(trailing_pct),
            "fixed_sl": float(fixed_sl) if fixed_sl is not None else None,
            "activation_price": float(activation_price) if activation_price is not None else None,
            "highest_price": entry_price,
            "trailing_active": False,
            "status": "pending",
        }

    # 3) Guardamos y mostramos **fuera** del lock
    state_manager.save_state()
    try:
        state_manager.recalc_link_blocked_from_open_ocos()
    except Exception:
        pass
    logger.info(f"OCO#{internal_id} creada (src=Wallet), qty={cantidad_link} LINK, trail%={trailing_pct}, SL@{fixed_sl}, Actv@{activation_price}")
    display_status()



def create_oco_when_balance(
    cantidad_link: float, trailing_pct: float, fixed_sl: float, activation_price: float
):
    """
    create_oco_when_balance <cantidad_link> <trailing_pct> <fixed_sl> <activation_price>
    Agenda una OCO para cuando tu balance de LINK sea suficiente.
    """
    try:
        account = get_account()
        free_link = next(float(a["free"]) for a in account["balances"] if a["asset"] == "LINK")
    except Exception as e:
        logger.warning(f"No pude obtener balance de LINK: {e}")
        return

    if free_link >= cantidad_link:
        create_oco_wallet(cantidad_link, trailing_pct, fixed_sl, activation_price)
    else:
        pending_ocos.append(
            {
                "cantidad_link": cantidad_link,
                "trailing_pct": trailing_pct,
                "fixed_sl": fixed_sl,
                "activation_price": activation_price,
            }
        )
        logger.info(f"OCO agendada para {cantidad_link} LINK cuando el balance sea suficiente.")

    save_state()
    display_status()


def protect_sl(internal_id: int, shift_price: float, new_sl: float):
    """protect_sl <internal_id> <shift_price> <new_sl> (stub)"""
    state_manager.protect_sl_internal(internal_id, shift_price, new_sl)
    save_state()
    logger.info(f"protect_sl llamado en OCO#{internal_id}: shift={shift_price}, new_sl={new_sl}")


def enable_rebound_sl(internal_id: int, rebound_pct: float, break_even_buffer: float):
    """enable_rebound_sl <internal_id> <rebound_pct> <break_even_buffer> (stub)"""
    state_manager.enable_rebound_sl_internal(internal_id, rebound_pct, break_even_buffer)
    save_state()
    logger.info(
        f"enable_rebound_sl llamado en OCO#{internal_id}: rebound%={rebound_pct}, buffer={break_even_buffer}"
    )


def edit_oco(
    internal_id: int,
    new_trailing_pct: float = None,
    new_fixed_sl: float = None,
    new_activation_price: float = None,
    new_rebound_pct: float = None,
    new_break_even_buffer: float = None,
):
    state_manager.edit_oco_internal(
        internal_id,
        new_trailing_pct,
        new_fixed_sl,
        new_activation_price,
        new_rebound_pct,
        new_break_even_buffer,
    )
    save_state()
    logger.info(f"OCO#{internal_id} editada.")
    display_status()


def cancel_oc(internal_id: int) -> None:
    with state_lock:
        o = next((x for x in orders if x.get("internal_id") == internal_id), None)
        if not o or o.get("status") != "NEW":
            logger.warning(f"OC#{internal_id} no cancelable.")
            return

        try:
            cancel_order(SYMBOL, o.get("binance_id"))
        except Exception as e:
            logging.warning("cancel_order failed for %s: %s", o.get("binance_id"), e)
        finally:
            # Siempre marcamos como cancelada, incluso si falló el cancel remoto
            o["status"] = "CANCELED"
            inv = float(o.get("usdt_invest", 0) or 0)
            state_manager.wallet_usdt += inv
            state_manager.wallet_locked_usdt -= inv

        # elimina OCO ligadas
        removed = 0
        for tid, ts in list(trailing_stops.items()):
            if ts.get("parent_oc") == internal_id and ts.get("status") == "pending":
                del trailing_stops[tid]
                removed += 1

    # Recalcular bloqueos de USDT tras cancelar
    try:
        state_manager.recalc_locked_from_open_orders(SYMBOL)
    except Exception:
        pass
    save_state()
    logger.info(f"OC#{internal_id} cancelada. {removed} OCO pendientes eliminadas.")
    display_status()


def cancel_oco(internal_id: int) -> None:
    """
    Cancela una OCO/trailing si existe y no está 'executed'.
    - Tolera claves como int o string en trailing_stops (por JSON).
    - Si la OCO proviene de una OC (parent_oc), libera la reserva en esa OC.
    """
    import state_manager

    def _get_ts_and_key(ts_dict, key):
        """Devuelve (ts, real_key) buscando por int/str indistintamente."""
        if not isinstance(ts_dict, dict):
            return None, None
        if key in ts_dict:
            return ts_dict[key], key
        skey = str(key)
        if skey in ts_dict:
            return ts_dict[skey], skey
        try:
            ikey = int(key)
            if ikey in ts_dict:
                return ts_dict[ikey], ikey
        except Exception:
            pass
        return None, None

    with state_manager.state_lock:
        ts, real_key = _get_ts_and_key(state_manager.trailing_stops, internal_id)
        if not ts:
            logger.warning(f"OCO#{internal_id} no encontrada.")
            return

        st = (ts.get("status") or "").lower()
        if st == "executed":
            logger.warning(f"OCO#{internal_id} no cancelable (ya ejecutada).")
            return

        # Liberar reserva de la OC, si la tuviera
        parent = ts.get("parent_oc")
        if parent is not None:
            for o in state_manager.orders:
                if o.get("internal_id") == parent:
                    if o.get("reserved_for_oco"):
                        o["reserved_for_oco"] = False
                    break

        # Eliminar la OCO usando la key real y, por las dudas, sus variantes
        state_manager.trailing_stops.pop(real_key, None)
        state_manager.trailing_stops.pop(str(real_key), None)
        try:
            state_manager.trailing_stops.pop(int(real_key), None)
        except Exception:
            pass

    state_manager.save_state()
    logger.info(f"OCO#{internal_id} cancelada.")


def cancel_oc_all():
    with state_lock:
        to_cancel = [o for o in orders if o.get("status") == "NEW"]
        if not to_cancel:
            return

        # Monto total que vuelve a la wallet
        total = sum(o.get("usdt_invest", 0.0) for o in to_cancel)

        for o in to_cancel:
            try:
                cancel_order(SYMBOL, o.get("binance_id"))
            except Exception as e:
                logging.warning(f"cancel_order failed for {o.get('binance_id')}: {e}")
            finally:
                # Siempre marcamos como cancelada, incluso si falló el cancel remoto
                o["status"] = "CANCELED"

        # Actualiza balances una sola vez con el total
        state_manager.wallet_usdt += total
        state_manager.wallet_locked_usdt -= total

        # Recalcular bloqueos de USDT
        try:
            state_manager.recalc_locked_from_open_orders(SYMBOL)
        except Exception:
            pass


def cancel_oco_all():
    with state_lock:
        total = sum(ts["quantity"] for ts in trailing_stops.values() if ts["status"] == "pending")
        state_manager.wallet_locked_link -= total
        state_manager.wallet_link += total
        trailing_stops.clear()

    save_state()
    logger.info(f"Canceladas todas las OCO ({total:.4f} LINK liberado).")
    display_status()


def cancel_all():
    """cancel_all: Cancela OC, OCO y scheduled."""
    state_manager.cancel_all_oc()
    state_manager.cancel_all_oco()
    state_manager.cancel_scheduled_orders()
    save_state()


def cancel_scheduled() -> None:
    """Cancela TODO lo programado (OC y OCO)."""
    state_manager.cancel_scheduled_orders()
    state_manager.cancel_scheduled_oco()
    save_state()
    logger.info("Todas las órdenes programadas (OC y OCO) han sido canceladas.")
    display_status()


def cancel_scheduled_oco() -> None:
    """Cancela OCOs programadas."""
    state_manager.cancel_scheduled_oco()
    save_state()
    logger.info("Todas las OCO programadas han sido canceladas.")
    display_status()


def cancel_scheduled_oc():
    """Cancela OCs programadas."""
    state_manager.cancel_scheduled_oc()


def clean_console():
    """
    clean_console
    Elimina de la lista interna las OC cuyo status sea 'CANCELED'.
    No toca Binance ni limpia la pantalla.
    """
    with state_lock:
        before = len(orders)
        # conservar solo órdenes que NO estén canceladas
        orders[:] = [o for o in orders if o.get("status") != "CANCELED"]
        removed = before - len(orders)
    save_state()
    logger.info(f"{removed} OC canceladas eliminadas del listado.")


def clean_console_all() -> None:
    """
    Limpia:
      - OC que NO están NEW (se quedan sólo las NEW)
      - OCO que NO están 'executed' (se quedan sólo las ejecutadas, por historial)
    """
    import state_manager
    removed_oc = 0
    removed_oco = 0
    with state_manager.state_lock:
        # Filtrar OC: conservamos sólo NEW
        new_list = [o for o in state_manager.orders if o.get("status") == "NEW"]
        removed_oc = len(state_manager.orders) - len(new_list)
        state_manager.orders[:] = new_list

        # Filtrar OCO: conservamos sólo las ejecutadas (histórico)
        if isinstance(state_manager.trailing_stops, dict):
            to_keep = {}
            for k, ts in state_manager.trailing_stops.items():
                if (ts.get("status") or "").lower() == "executed":
                    to_keep[k] = ts
                else:
                    removed_oco += 1
            state_manager.trailing_stops.clear()
            state_manager.trailing_stops.update(to_keep)

    state_manager.save_state()
    logger.info(f"{removed_oc} OC y {removed_oco} OCO limpiadas de la lista.")


def visual_oc():
    """visual_oc: Muestra la visualización de OC."""
    state_manager.visual_oc_internal()


def pending_orders_info():
    """pending_orders_info: Muestra OC/OCO pendientes."""
    logger.info(f"Órdenes OC pendientes: {pending_orders}")
    logger.info(f"Órdenes OCO pendientes: {pending_ocos}")


def oco_info(identifier: int):
    """oco_info <identifier>: Detalle de OCO."""
    state_manager.oco_info_internal(identifier)


def piramide():
    """piramide: Muestra pirámide de stops."""
    state_manager.piramide_internal()


def status():
    display_status()


def reconcile_open_orders(symbol: str) -> None:
    """
    Reconcilia órdenes abiertas desde la API con el estado local al iniciar.
    - Consulta be.get_open_orders(symbol).
    - Mapea por orderId y actualiza estados locales (NEW/PARTIALLY_FILLED/FILLED/CANCELED).
    - Crea placeholders para órdenes que existen en API pero no localmente (marcadas "recovered").
    - Tolera errores de API (-2014/-2015).
    """
    from alpha_bot.adapters import backend as be
    from state_manager import register_new_oc

    logger.info(f"Reconciliando órdenes abiertas para {symbol}...")

    try:
        open_api = be.get_open_orders(symbol)
    except Exception as e:
        msg = str(e)
        if "-2014" in msg or "-2015" in msg:
            logger.warning("Reconcile: claves API inválidas (-2014/-2015). Omito reconciliación.")
            return
        logger.warning(f"Reconcile: error obteniendo órdenes abiertas: {e}")
        return

    if not open_api:
        logger.info("Reconcile: no hay órdenes abiertas en API.")
        return

    recovered = 0
    updated = 0

    with state_lock:
        # Mapear por orderId
        local_by_oid = {str(o.get("binance_id")): o for o in orders if o.get("binance_id")}

        for api_order in open_api:
            try:
                oid = str(api_order.get("orderId"))
                status_api = (api_order.get("status") or "").upper()
                price_api = float(api_order.get("price") or 0.0)
                qty_api = float(api_order.get("origQty") or 0.0)
            except Exception:
                continue

            if oid in local_by_oid:
                # Actualizar estado local
                local = local_by_oid[oid]
                old_status = (local.get("status") or "").upper()
                if old_status != status_api:
                    local["status"] = status_api
                    updated += 1
            else:
                # Crear placeholder: orden existe en API pero no localmente
                approx_usdt = price_api * qty_api if price_api and qty_api else 0.0
                register_new_oc(
                    binance_id=oid,
                    limit_price=price_api,
                    usdt_invest=approx_usdt,
                    quantity=qty_api,
                    reserved_for_oco=False,
                )
                recovered += 1

    save_state()
    logger.info(f"Reconcile: {recovered} órdenes recuperadas, {updated} actualizadas.")
    if recovered or updated:
        display_status()

