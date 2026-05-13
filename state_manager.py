# File: state_manager.py

import atexit
import json
import logging
import os
import threading
import time as _time
from datetime import datetime, timezone
from time import time
import errno

from config import config
from utils import fmt_float
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)

# ——————————————————————————————————————————————
# Configuración y estado global
# ——————————————————————————————————————————————
_ENV = (os.getenv("ALPHA_ENV", "mock") or "mock").lower()
# Archivo de estado namespaced por entorno
_DEFAULT_STATE = f"state_{_ENV}.json"
_LEGACY_FILE_1 = "state.json"           # legacy explícito
_LEGACY_FILE_2 = "binance_state.json"   # legacy anterior

STATE_FILE = os.getenv("STATE_FILE", _DEFAULT_STATE)
LOCK_FILE  = os.getenv("STATE_LOCK_FILE", f"{os.path.splitext(STATE_FILE)[0]}.lock")
log = logging.getLogger(__name__)

# Locks
state_lock = threading.RLock()        # protege estructuras en memoria
_save_lock = threading.Lock()         # asegura un único escritor a disco

wallet_usdt        = 0.0
wallet_locked_usdt = 0.0
wallet_link        = 0.0
wallet_locked_link = 0.0
usdt_blocked       = 0.0  # alias visible para UI
link_blocked       = 0.0  # alias visible para UI
wallet_bnb         = 0.0

orders           = []
order_id_counter = 1
trailing_stops   = {}

pending_orders       = []  # OC programadas
pending_ocos         = []  # OC+OCO programadas
pending_balance_ocos = []  # OCO “wallet” programadas

last_sync_time = 0.0

# Consumo diario de notional (seguridad)
daily_notional_date: str | None = None
daily_notional_used: float = 0.0

# Estado global de precios (cache del polling cada 5s)
current_price   = None  # float - precio ticker actual
last_poll_ts    = None  # float - timestamp del último poll exitoso
last_kline_high = None  # float - compatibilidad legacy
last_kline_low  = None  # float - compatibilidad legacy
last_klines = []  # list - últimas 5 velas 1m (para detección de cruce)

# Balances API (cache del polling)
wallet_api = {}  # dict {asset: free_amount}
usdt_free = 0.0
link_free = 0.0
bnb_free = 0.0

# --- Config paper wallet ---
PAPER_USDT_START = float(os.getenv("PAPER_USDT_START", "10000"))
PAPER_LINK_START = float(os.getenv("PAPER_LINK_START", "0"))
PAPER_FEE_RATE   = float(os.getenv("PAPER_FEE_RATE", "0.001"))  # 0.1%
PAPER_FEE_IN_BNB = os.getenv("PAPER_FEE_IN_BNB", "0") == "1"

_paper_wallet_initialized = False


def _get_backend() -> str:
    """
    Devuelve el BACKEND real desde la fachada (evita depender de env).
    Import local para no crear ciclos al importar el módulo.
    """
    try:
        from alpha_bot.adapters import backend as be
        return (be.BACKEND or "live").lower()
    except Exception:
        # fallback defensivo
        return os.getenv("ALPHA_ENV", os.getenv("BACKEND", "live")).lower()


def ensure_paper_wallet_initialized():
    """Inicializa la wallet virtual al entrar en PAPER si aún no se hizo."""
    global _paper_wallet_initialized, wallet_usdt, wallet_locked_usdt, wallet_link, wallet_locked_link
    if _get_backend() != "paper":
        return
    if _paper_wallet_initialized:
        return
    wallet_usdt = float(PAPER_USDT_START)
    wallet_locked_usdt = 0.0
    wallet_link = float(PAPER_LINK_START)
    wallet_locked_link = 0.0
    _paper_wallet_initialized = True
    save_state()


# --- Recalcular wallet a partir de estado (solo PAPER) ---
def _recalc_wallet_from_state_if_paper() -> None:
    """
    En BACKEND=paper reconstruye saldos a partir de orders/trailing_stops
    para que, al reabrir el bot, la wallet quede coherente sin depender
    del último snapshot guardado.
    """
    if _get_backend() != "paper":
        return  # en live/testnet no tocamos nada

    global wallet_usdt, wallet_locked_usdt, wallet_link, wallet_locked_link

    total_usdt = float(wallet_usdt or 0.0)
    total_link = float(wallet_link or 0.0)
    locked_usdt = 0.0
    locked_link = 0.0

    # OC: NEW → bloquea USDT
    for o in orders:
        st = (o.get("status") or "").upper()
        inv = float(o.get("usdt_invest", 0) or 0.0)
        if st == "NEW":
            locked_usdt += inv

    # OCO/trailing ejecutadas: resta LINK y suma USDT
    for ts in trailing_stops.values():
        if (ts.get("status") or "").lower() == "executed":
            q = float(ts.get("quantity", 0) or 0.0)
            val = float(ts.get("executed_value", 0) or 0.0)
            total_link -= q
            total_usdt += val

    wallet_usdt = round(total_usdt, 2)
    wallet_locked_usdt = round(locked_usdt, 2)
    wallet_link = round(total_link, 4)
    wallet_locked_link = round(locked_link, 4)


# ——————————————————————————————————————————————
# Helpers de lock de archivo (OS-level) y utils de persistencia
# ——————————————————————————————————————————————
def _acquire_file_lock(lock_path: str, timeout: float = 5.0):
    """
    Toma un lock mediante creación exclusiva de archivo. Reintenta con backoff
    exponencial suave hasta timeout.
    """
    start_ts = time()
    attempt = 0
    while True:
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR
            fd = os.open(lock_path, flags, 0o600)
            try:
                os.write(fd, str(os.getpid()).encode("ascii"))
            except Exception:
                pass
            return fd
        except FileExistsError:
            attempt += 1
            if time() - start_ts > timeout:
                raise TimeoutError(f"No pude tomar lock {lock_path} tras {timeout}s (intentos={attempt})")
            _time.sleep(min(0.2 * attempt, 1.0))


def _release_file_lock(fd, lock_path: str):
    try:
        if fd is not None:
            os.close(fd)
    except Exception:
        pass
    try:
        os.remove(lock_path)
    except FileNotFoundError:
        pass
    except Exception:
        pass


def _get_state_dict() -> dict:
    """Snapshot consistente del estado actual para persistir en disco."""
    with state_lock:
        return {
            "orders": orders,
            "trailing_stops": trailing_stops,
            "wallet_usdt": wallet_usdt,
            "wallet_locked_usdt": wallet_locked_usdt,
            "wallet_link": wallet_link,
            "wallet_locked_link": wallet_locked_link,
            "pending_orders": pending_orders,
            "pending_ocos": pending_ocos,
            "pending_balance_ocos": pending_balance_ocos,
            "order_id_counter": order_id_counter,
        }


def _cleanup_stale_lock_and_tmps(max_lock_age_minutes: float = 10.0) -> None:
    """
    Limpia artefactos huérfanos: lock viejo y archivos .tmp del estado.
    No levanta excepciones.
    """
    try:
        # Lock zombie (antiguo)
        if os.path.exists(LOCK_FILE):
            try:
                st = os.stat(LOCK_FILE)
                age_sec = max(0.0, time() - float(getattr(st, "st_mtime", time())))
                if age_sec > max_lock_age_minutes * 60.0:
                    os.remove(LOCK_FILE)
            except Exception:
                pass

        # Limpiar .tmp huérfanos del mismo directorio
        state_dir = os.path.dirname(STATE_FILE) or "."
        state_base = os.path.basename(STATE_FILE)
        for name in os.listdir(state_dir):
            if not name.startswith(state_base + ".") or not name.endswith(".tmp"):
                continue
            tmp_path = os.path.join(state_dir, name)
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    except Exception:
        pass


def reset_paper_wallet(usdt: float | None = None, link: float | None = None):
    """Resetea la wallet virtual y borra pendientes/activos de paper."""
    global wallet_usdt, wallet_locked_usdt, wallet_link, wallet_locked_link
    if _get_backend() != "paper":
        logger.info("reset_paper_wallet: sólo disponible en BACKEND=paper")
        return
    wallet_usdt = float(PAPER_USDT_START if usdt is None else usdt)
    wallet_locked_usdt = 0.0
    wallet_link = float(PAPER_LINK_START if link is None else link)
    wallet_locked_link = 0.0

    orders[:] = []
    trailing_stops.clear()
    pending_orders[:] = []
    pending_ocos[:] = []
    save_state()
    logger.info(f"Wallet PAPER reseteada: USDT={wallet_usdt:.2f}, LINK={wallet_link:.4f}")


def tick_trailing(last_price: float) -> None:
    """
    Evalúa/actualiza todas las OCO/Trailing con el último precio (close/spot).
    Reglas:
      - SL fijo se evalúa SIEMPRE (esté o no activo el trailing).
      - activation_price sólo enciende el trailing (seguir máximos).
      - Con trailing activo: ejecuta si lp <= max(fixed_sl, dyn_sl).
    """
    if last_price is None:
        return

    try:
        lp = float(last_price)
    except Exception:
        return

    EPS = 1e-9
    to_execute = []  # (oid, exec_price, qty, executed_by)
    now_ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    with state_lock:
        for oid, ts in list(trailing_stops.items()):
            st = (ts.get("status") or "").lower()
            if st not in ("pending", "active", "armed"):
                continue

            # qty válida
            try:
                qty = float(ts.get("quantity", 0.0) or 0.0)
            except Exception:
                qty = 0.0
            if qty <= 0:
                continue

            # lecturas
            actv      = float(ts.get("activation_price")) if ts.get("activation_price") is not None else None
            sl_fixed  = float(ts.get("fixed_sl")) if ts.get("fixed_sl") is not None else None
            trail_pct = float(ts.get("trailing_pct") or 0.0)
            highest   = float(ts.get("highest_price") or 0.0)
            trailing_on = bool(ts.get("trailing_active"))

            # 0) SL FIJO SIEMPRE
            if sl_fixed is not None and lp <= (sl_fixed + EPS):
                to_execute.append((oid, sl_fixed, qty, "SL"))
                continue

            # 1) Encender trailing
            if not trailing_on:
                if actv is None or (lp + EPS) >= actv:
                    ts["trailing_active"] = True
                    ts["status"] = "armed"
                    ts["highest_price"] = max(highest, lp)
                    highest = ts["highest_price"]
                    trailing_on = True

            # 2) Con trailing ON → actualizar high y chequear dyn SL
            if trailing_on:
                if lp > highest:
                    ts["highest_price"] = lp
                    highest = lp

                dyn_sl = None
                if trail_pct > 0.0 and highest > 0.0:
                    dyn_sl = highest * (1.0 - trail_pct / 100.0)

                if dyn_sl is not None and lp <= (dyn_sl + EPS):
                    to_execute.append((oid, dyn_sl, qty, "TRAIL"))

        # Ejecutar (paper: mueve wallet)
        for oid, exec_price, qty, reason in to_execute:
            ts = trailing_stops.get(oid)
            if not ts or (ts.get("status") or "").lower() in ("executed", "canceled"):
                continue

            global wallet_locked_link, wallet_usdt
            release = min(float(qty), float(wallet_locked_link or 0.0))
            wallet_locked_link = float(wallet_locked_link or 0.0) - release

            usdt_gain = float(exec_price) * float(qty)
            wallet_usdt = float(wallet_usdt or 0.0) + usdt_gain

            ts["status"] = "executed"
            ts["executed_by"] = reason
            ts["executed_at"] = now_ts
            ts["executed_value"] = usdt_gain

    try:
        save_state()
    except Exception:
        pass


def _parse_iso_utc(s: str | None) -> datetime:
    if not s:
        return datetime.now(timezone.utc)
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def backfill_trailing_from_klines(klines: list[list]) -> None:
    """
    Usa velas 1m para activar/actualizar/ejecutar trailing (ver docstring anterior).
    klines: [openTime, open, high, low, close, vol, closeTime, ...]
    """
    if not klines:
        return

    candles = []
    for k in klines:
        try:
            open_ms  = int(k[0])
            high     = float(k[2])
            low      = float(k[3])
            close_ms = int(k[6])
        except Exception:
            continue
        candles.append({"open_ms": open_ms, "close_ms": close_ms, "high": high, "low": low})

    if not candles:
        return

    to_execute = []  # (oid, exec_price, qty, reason)
    now_ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    with state_lock:
        for oid, ts in list(trailing_stops.items()):
            st = (ts.get("status") or "").lower()
            if st not in ("pending", "active"):
                continue

            try:
                qty = float(ts.get("quantity", 0.0) or 0.0)
            except Exception:
                qty = 0.0
            if qty <= 0:
                continue

            created_at = _parse_iso_utc(ts.get("created_at"))
            created_ms = int(created_at.timestamp() * 1000)

            recent = [c for c in candles if c["close_ms"] >= created_ms]
            if not recent:
                continue

            actv      = float(ts.get("activation_price")) if ts.get("activation_price") is not None else None
            sl_fixed  = float(ts.get("fixed_sl")) if ts.get("fixed_sl") is not None else None
            trail_pct = float(ts.get("trailing_pct") or 0.0)
            highest   = float(ts.get("highest_price") or 0.0)
            trailing_on = bool(ts.get("trailing_active"))

            # 0) SL fijo
            if sl_fixed is not None:
                min_low = min(c["low"] for c in recent)
                if min_low <= sl_fixed:
                    to_execute.append((oid, sl_fixed, qty, "SL"))
                    continue

            # 1) Activación del trailing
            if not trailing_on:
                if actv is None:
                    ts["trailing_active"] = True
                    ts["status"] = "active"
                    new_high = max([highest] + [c["high"] for c in recent])
                    ts["highest_price"] = new_high
                    highest = new_high
                    trailing_on = True
                else:
                    crossed = any(c["high"] >= actv for c in recent)
                    if crossed:
                        ts["trailing_active"] = True
                        ts["status"] = "active"
                        first_idx = next((i for i, c in enumerate(recent) if c["high"] >= actv), None)
                        seg = recent[first_idx:] if first_idx is not None else recent
                        new_high = max([highest] + [c["high"] for c in seg])
                        ts["highest_price"] = new_high
                        highest = new_high
                        trailing_on = True

            # 2) Actualizar highest + 3) evaluar dyn SL
            if trailing_on:
                if recent:
                    new_high = max([highest] + [c["high"] for c in recent])
                    if new_high > highest:
                        ts["highest_price"] = new_high
                        highest = new_high

                if trail_pct > 0 and highest > 0:
                    dyn_sl = highest * (1.0 - trail_pct / 100.0)
                    min_low = min(c["low"] for c in recent)
                    if min_low <= dyn_sl:
                        to_execute.append((oid, dyn_sl, qty, "TRAIL"))

        # Ejecutar (paper)
        for oid, exec_price, qty, reason in to_execute:
            ts = trailing_stops.get(oid)
            if not ts or (ts.get("status") or "").lower() in ("executed", "canceled"):
                continue

            global wallet_locked_link, wallet_usdt
            release = min(float(qty), float(wallet_locked_link or 0.0))
            wallet_locked_link = float(wallet_locked_link or 0.0) - release

            usdt_gain = float(exec_price) * float(qty)
            wallet_usdt = float(wallet_usdt or 0.0) + usdt_gain

            ts["status"] = "executed"
            ts["executed_by"] = reason
            ts["executed_at"] = now_ts
            ts["executed_value"] = usdt_gain

    try:
        save_state()
    except Exception:
        pass


# ——————————————————————————————————————————————
# Persistencia de estado (con lock y reintentos)
# ——————————————————————————————————————————————
def load_state() -> None:
    """
    Carga el estado desde STATE_FILE y, si estamos en PAPER,
    recalcula bloqueos (no saldos) a partir de orders/trailing_stops
    para que el saldo quede consistente al reabrir.
    """
    global orders, trailing_stops, wallet_usdt, wallet_locked_usdt, wallet_link, wallet_locked_link
    global pending_orders, pending_ocos, pending_balance_ocos, order_id_counter

    try:
        # Limpieza defensiva de arranque (opc.)
        _cleanup_stale_lock_and_tmps()

        # Migración legacy: si estamos en mock y existe state.json/binance_state.json, renombrar a state_mock.json
        if not os.path.exists(STATE_FILE):
            try:
                if _ENV == "mock":
                    if os.path.exists(_LEGACY_FILE_1) and not os.path.exists(_DEFAULT_STATE):
                        os.replace(_LEGACY_FILE_1, _DEFAULT_STATE)
                        logger.info("Migré estado legacy 'state.json' a '%s'", _DEFAULT_STATE)
                    elif os.path.exists(_LEGACY_FILE_2) and not os.path.exists(_DEFAULT_STATE):
                        os.replace(_LEGACY_FILE_2, _DEFAULT_STATE)
                        logger.info("Migré estado legacy 'binance_state.json' a '%s'", _DEFAULT_STATE)
            except Exception as _e:
                log.warning(f"migración de estado legacy falló: {_e}")
            if not os.path.exists(STATE_FILE):
                return

        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        with state_lock:
            orders = data.get("orders", [])
            trailing_stops = data.get("trailing_stops", {})

            if isinstance(trailing_stops, dict):
                try:
                    trailing_stops = {int(k): v for k, v in trailing_stops.items()}
                except Exception:
                    pass

            wallet_usdt        = float(data.get("wallet_usdt", 0.0) or 0.0)
            wallet_locked_usdt = float(data.get("wallet_locked_usdt", 0.0) or 0.0)
            wallet_link        = float(data.get("wallet_link", 0.0) or 0.0)
            wallet_locked_link = float(data.get("wallet_locked_link", 0.0) or 0.0)
            # Nota: wallet_bnb no se persiste (se sincroniza en runtime)

            pending_orders       = data.get("pending_orders", [])
            pending_ocos         = data.get("pending_ocos", [])
            pending_balance_ocos = data.get("pending_balance_ocos", [])

            order_id_counter = int(data.get("order_id_counter", 1) or 1)

        _recalc_wallet_from_state_if_paper()

    except Exception as e:
        log.warning(f"load_state: no se pudo cargar {STATE_FILE}: {e}")

    # Normalizar contador IDs
    try:
        max_oc_id = max((int(o.get("internal_id", 0) or 0) for o in orders), default=0)
        max_ts_id = max((int(ts.get("internal_id", 0) or 0) for ts in trailing_stops.values()), default=0)
        next_id = max(max_oc_id, max_ts_id) + 1
        if order_id_counter < next_id:
            order_id_counter = next_id
    except Exception:
        order_id_counter = max(order_id_counter, 1)


def save_state() -> None:
    """Escritura atómica y con lock para Windows."""
    data_bytes = json.dumps(_get_state_dict(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp_name = f"{STATE_FILE}.{os.getpid()}.{int(time()*1000)}.tmp"

    acquired = _save_lock.acquire(timeout=2.0)
    if not acquired:
        logger.warning("save_state: no pude adquirir _save_lock tras 2s; omito guardado.")
        return

    try:
        lock_fd = None
        try:
            lock_fd = _acquire_file_lock(LOCK_FILE, timeout=2.0)

            # Escribir a temp único
            with open(tmp_name, "wb") as f:
                f.write(data_bytes)
                f.flush()
                os.fsync(f.fileno())

            # Reemplazo atómico con reintentos controlados
            max_tries = 10
            success = False
            for i in range(1, max_tries + 1):
                try:
                    os.replace(tmp_name, STATE_FILE)
                    success = True
                    break
                except PermissionError as e:
                    if i == max_tries:
                        log.warning("save_state: desistí tras %d intentos: %s", i, e)
                        break
                    _time.sleep(0.2 * i)
                except OSError as e:
                    winerr = getattr(e, "winerror", None)
                    if winerr in (5, 32) and i < max_tries:
                        _time.sleep(0.2 * i)
                        continue
                    if i == max_tries:
                        log.warning("save_state: desistí tras %d intentos: %s", i, e)
                    break

            # Si falló, intentar limpiar tmp para no dejar residuos
            if not success:
                try:
                    if os.path.exists(tmp_name):
                        os.remove(tmp_name)
                except Exception:
                    pass
        finally:
            _release_file_lock(lock_fd, LOCK_FILE)
            # cleanup adicional por si quedó el tmp
            try:
                if os.path.exists(tmp_name):
                    os.remove(tmp_name)
            except Exception:
                pass
    finally:
        _save_lock.release()


# ——————————————————————————————————————————————
# API-first: registro local mínimo al crear OC en Binance
# ——————————————————————————————————————————————
# === Registro inmediato de OC creadas en la API (TESTNET/LIVE) ===
# === Registro inmediato de OC creadas en la API (TESTNET/LIVE) ===
def register_new_oc(
    binance_id: str | int,
    limit_price: float,
    usdt_invest: float,
    quantity: float,
    reserved_for_oco: bool = False,
) -> int:
    """
    Inserta una OC 'NEW' en memoria y disco para que aparezca al instante
    luego de crearla en la API. Devuelve el internal_id asignado.
    """
    from utils import current_timestamp

    global order_id_counter, orders
    with state_lock:
        iid = order_id_counter
        order_id_counter += 1
        orders.append({
            "internal_id": iid,
            "binance_id": binance_id,
            "status": "NEW",
            "limit_price": float(limit_price),
            "usdt_invest": float(usdt_invest),
            "quantity": float(quantity),
            "created_at": current_timestamp(),
            "filled_at": None,
            # Si más tarde querés autocrear OCO al fill:
            # "reservation": {"kind": "oco_on_fill", "params": {...}}
            "reserved_for_oco": bool(reserved_for_oco),
        })
    save_state()
    return iid

# ——————————————————————————————————————————————
# Sincronización de órdenes (OC)
# ——————————————————————————————————————————————
def sync_orders():
    """
    Sincroniza el estado de las OC con el backend:
      - Reconciliamos abiertas desde get_open_orders (API → local).
      - Luego, por cada orden local con binance_id, preguntamos get_order y
        reflejamos FILLED/CANCELED en wallet y en el historial.
    Nota: en PAPER, los fills los simula el “exchange” papel.
    """
    global wallet_usdt, wallet_locked_usdt, wallet_link

    from alpha_bot.adapters import backend as be
    from utils import current_timestamp

    symbol = config['symbol']

    # --- Reconciliar con la API: asegurar que TODA orden abierta esté en "orders"
    try:
        open_api = be.get_open_orders(symbol) or []
    except Exception as e:
        msg = str(e)
        if "-2014" in msg or "-2015" in msg:
            # Import the global variable from trail_manager
            import trail_manager
            if not trail_manager._sync_orders_disabled:
                logging.warning("sync_orders: API keys inválidas (-2014/-2015). Deshabilito sync de órdenes.")
            trail_manager._sync_orders_disabled = True
        else:
            logging.warning(f"sync_orders: get_open_orders fallo: {e}")
        open_api = []

    with state_lock:
        local_by_binid = {str(o.get("binance_id")): o for o in orders if o.get("binance_id")}

    for ao in open_api:
        try:
            order_id   = str(ao.get("orderId"))
            price      = float(ao.get("price") or 0.0)
            orig_qty   = float(ao.get("origQty") or 0.0)
        except Exception:
            continue

        if order_id not in local_by_binid:
            approx_usdt = price * orig_qty if price and orig_qty else 0.0
            register_new_oc(order_id, price, approx_usdt, orig_qty, reserved_for_oco=False)

    # --- Consultar estado real por cada orden local con binance_id
    with state_lock:
        for o in orders:
            bin_id = o.get('binance_id')
            if not bin_id:
                continue

            try:
                info = be.get_order(symbol, str(bin_id))
                st = (info.get('status') or "").upper()
            except Exception as e:
                msg = str(e)
                if "-2014" in msg or "-2015" in msg:
                    # Import the global variable from trail_manager
                    import trail_manager
                    if not trail_manager._sync_orders_disabled:
                        logging.warning("sync_orders: API keys inválidas (-2014/-2015). Deshabilito sync de órdenes.")
                    trail_manager._sync_orders_disabled = True
                else:
                    logging.warning(f"sync_orders: get_order fallo para {bin_id}: {e}")
                continue

            prev = (o.get('status') or '').upper()
            o['status'] = st

            if st == "FILLED" and prev != "FILLED":
                o['filled_at'] = current_timestamp()

                qty  = float(o.get('quantity') or 0.0)     # LINK comprada
                cost = float(o.get('usdt_invest') or 0.0)  # USDT bloqueados

                wallet_locked_usdt -= cost
                wallet_link        += qty

                # Reserva OCO-on-fill (si existiera)
                res = o.get("reservation") or {}
                if res.get("kind") == "oco_on_fill":
                    params = res.get("params") or {}
                    trailing_pct     = float(params.get("trailing_pct", 0.0))
                    fixed_sl         = float(params.get("fixed_sl", 0.0))
                    activation_price = params.get("activation_price")

                    # Entry price (aprox): ticker actual o limit
                    try:
                        entry_price = float(be.get_link_price())
                    except Exception:
                        entry_price = float(o.get("limit_price", 0.0))

                    internal_id = o.get("internal_id")
                    qty = float(o.get("quantity") or 0.0)

                    global trailing_stops, order_id_counter
                    ts_id = order_id_counter
                    order_id_counter += 1

                    trailing_stops[ts_id] = {
                        "source": "OC_OCO",
                        "internal_id": ts_id,
                        "entry_price": entry_price,
                        "quantity": qty,
                        "trailing_pct": trailing_pct,
                        "fixed_sl": fixed_sl,
                        "activation_price": activation_price,
                        "highest_price": entry_price,
                        "trailing_active": False,
                        "status": "pending",
                        "linked_oc_internal_id": internal_id,
                        "created_at": current_timestamp(),
                    }

                    o["reservation_consumed"] = True
                    o.pop("reservation", None)

                    # Reservar LINK por la OCO creada al fill
                    try:
                        reserve_link(qty)
                        recalc_link_blocked_from_open_ocos()
                    except Exception:
                        pass

            elif st == "CANCELED" and prev != "CANCELED":
                inv = float(o.get('usdt_invest', 0.0) or 0.0)
                wallet_usdt        += inv
                wallet_locked_usdt -= inv

    save_state()


# ——————————————————————————————————————————————
# Sincronización de wallet
# ——————————————————————————————————————————————
def update_wallet_from_account(acct: dict) -> None:
    global wallet_usdt, wallet_link, wallet_bnb, last_sync_time

    try:
        balances = acct.get("balances", [])
    except Exception:
        logger.warning("state_manager: update_wallet_from_account sin balances en cuenta")
        return

    for b in balances:
        asset = (b.get("asset") or "").upper()
        free = float(b.get("free", 0))

        if asset == "USDT":
            wallet_usdt = free
        elif asset == "LINK":
            wallet_link = free
        elif asset == "BNB":
            wallet_bnb = free

    last_sync_time = time()


def reserve_usdt(amount: float) -> None:
    """Incrementa USDT bloqueado y reduce disponible (no permite negativos)."""
    global wallet_usdt, wallet_locked_usdt
    if amount <= 0:
        return
    with state_lock:
        wallet_usdt = float(wallet_usdt or 0.0) - float(amount)
        wallet_locked_usdt = float(wallet_locked_usdt or 0.0) + float(amount)
        if wallet_usdt < 0:
            wallet_usdt = 0.0
        # reflejar alias
        global usdt_blocked
        usdt_blocked = max(0.0, float(wallet_locked_usdt))


def release_usdt(amount: float) -> None:
    """Reduce USDT bloqueado (no dejar negativo)."""
    global wallet_locked_usdt
    if amount <= 0:
        return
    with state_lock:
        wallet_locked_usdt = float(wallet_locked_usdt or 0.0) - float(amount)
        if wallet_locked_usdt < 0:
            wallet_locked_usdt = 0.0
        global usdt_blocked
        usdt_blocked = max(0.0, float(wallet_locked_usdt))


def reserve_link(qty: float) -> None:
    """Bloquea LINK (para OCO)."""
    if qty <= 0:
        return
    with state_lock:
        global wallet_link, wallet_locked_link, link_blocked
        wallet_link = float(wallet_link or 0.0) - float(qty)
        if wallet_link < 0:
            wallet_link = 0.0
        wallet_locked_link = float(wallet_locked_link or 0.0) + float(qty)
        link_blocked = max(0.0, float(wallet_locked_link))


def release_link(qty: float) -> None:
    """Libera LINK bloqueado."""
    if qty <= 0:
        return
    with state_lock:
        global wallet_locked_link, link_blocked
        wallet_locked_link = float(wallet_locked_link or 0.0) - float(qty)
        if wallet_locked_link < 0:
            wallet_locked_link = 0.0
        link_blocked = max(0.0, float(wallet_locked_link))


def recalc_locked_from_open_orders(symbol: str) -> None:
    """Consulta órdenes abiertas y recalcula USDT bloqueado: sum(price*origQty)."""
    try:
        from alpha_bot.adapters import backend as be
        opens = be.get_open_orders(symbol) or []
    except Exception as e:
        logger.warning(f"recalc_locked_from_open_orders: no se pudo consultar API: {e}")
        return

    total = 0.0
    for o in opens:
        try:
            p = float(o.get("price") or 0.0)
            q = float(o.get("origQty") or 0.0)
            total += p * q
        except Exception:
            continue

    # cuantizar a centavos
    total = float(int(total * 100 + 0.5)) / 100.0
    with state_lock:
        global wallet_locked_usdt, usdt_blocked
        wallet_locked_usdt = max(0.0, total)
        usdt_blocked = wallet_locked_usdt


def recalc_link_blocked_from_open_ocos() -> None:
    """Suma qty de OCO pendientes y setea link_blocked."""
    total = 0.0
    with state_lock:
        for ts in (trailing_stops or {}).values():
            try:
                if (ts.get("status") or "").lower() == "pending":
                    total += float(ts.get("quantity") or 0.0)
            except Exception:
                continue
        global wallet_locked_link, link_blocked
        wallet_locked_link = max(0.0, total)
        link_blocked = wallet_locked_link


def update_wallet_from_binance() -> None:
    """
    LIVE/TESTNET: sincroniza balances desde el exchange.
    PAPER: NO toca los balances locales (la wallet es simulada).
    """
    try:
        from alpha_bot.adapters.backend import BACKEND, get_account
    except Exception:
        return

    if (BACKEND or "live").lower() == "paper":
        return

    acct = get_account()
    if not acct or "balances" not in acct:
        return

    usdt_free = usdt_locked = link_free = link_locked = 0.0
    bnb_free = 0.0

    for b in acct.get("balances", []):
        a = (b.get("asset") or "").upper()
        if a == "USDT":
            usdt_free   = float(b.get("free", 0) or 0.0)
            usdt_locked = float(b.get("locked", 0) or 0.0)
        elif a == "LINK":
            link_free   = float(b.get("free", 0) or 0.0)
            link_locked = float(b.get("locked", 0) or 0.0)
        elif a == "BNB":
            bnb_free = float(b.get("free", 0) or 0.0)

    with state_lock:
        global wallet_usdt, wallet_locked_usdt, wallet_link, wallet_locked_link, wallet_bnb
        wallet_usdt        = usdt_free
        wallet_locked_usdt = usdt_locked
        wallet_link        = link_free
        wallet_locked_link = link_locked
        wallet_bnb         = bnb_free

    save_state()


# ——————————————————————————————————————————————
# Procesar OCO “when balance”
# ——————————————————————————————————————————————
def process_balance_ocos():
    """
    Cada ciclo, comprobar pending_balance_ocos:
    si wallet_link >= cantidad_link → invocar create_oco_wallet_internal.
    """
    with state_lock:
        for p in list(pending_balance_ocos):
            needed = p['cantidad_link']
            if wallet_link >= needed:
                create_oco_wallet_internal(
                    p['cantidad_link'],
                    p['trailing_pct'],
                    p['fixed_sl'],
                    p.get('activation_price')
                )
    # save_state se hace dentro de create_oco_wallet_internal


# ——————————————————————————————————————————————
# Scheduling OC / OCO
# ——————————————————————————————————————————————
def schedule_order(limit_price, usdt_amount):
    pending_orders.append({
        'limit_price': limit_price,
        'usdt_amount': usdt_amount
    })


def schedule_oc_oco(limit_price, usdt_amount, trailing_pct, fixed_sl, activation_price=None):
    pending_ocos.append({
        'limit_price':      limit_price,
        'usdt_amount':      usdt_amount,
        'trailing_pct':     trailing_pct,
        'fixed_sl':         fixed_sl,
        'activation_price': activation_price
    })


# ——————————————————————————————————————————————
# Cancelaciones (pendientes en memoria)
# ——————————————————————————————————————————————
def cancel_all_oc(ids=None):
    global pending_orders
    if ids:
        pending_orders[:] = [o for o in pending_orders if o.get('internal_id') not in ids]
    else:
        pending_orders.clear()


def cancel_all_oco(ids=None):
    global pending_ocos
    if ids:
        pending_ocos[:] = [o for o in pending_ocos if o.get('internal_id') not in ids]
    else:
        pending_ocos.clear()


def cancel_scheduled_orders():
    pending_orders.clear()


def cancel_scheduled_oc():
    pending_orders.clear()


def cancel_scheduled_oco():
    pending_ocos.clear()


# ——————————————————————————————————————————————
# OCO builders y stubs mínimos
# ——————————————————————————————————————————————
def create_oco_from_filled(internal_id, trailing_pct, fixed_sl, activation_price=None):
    # TODO: si necesitás esta ruta, replicar bloque FILLED de sync_orders
    pass


def create_oco_wallet_internal(cantidad_link, trailing_pct, fixed_sl, activation_price=None):
    """
    Crea OCO wallet de inmediato, bloqueando el LINK en wallet,
    registrándola en trailing_stops y quitando de pending_balance_ocos.
    """
    global wallet_link, wallet_locked_link, order_id_counter

    from display_manager import display_status
    from utils import current_timestamp

    with state_lock:
        if cantidad_link > wallet_link:
            logger.warning(f"No hay LINK suficiente para OCO interna ({wallet_link:.4f} disponible).")
            return
        wallet_link        -= cantidad_link
        wallet_locked_link += cantidad_link

        internal_id = order_id_counter
        order_id_counter += 1

        entry_price = activation_price or current_price or 0.0
        trailing_stops[internal_id] = {
            "source":           "wallet",
            "internal_id":      internal_id,
            "entry_price":      entry_price,
            "quantity":         cantidad_link,
            "trailing_pct":     trailing_pct,
            "fixed_sl":         fixed_sl,
            "activation_price": activation_price,
            "highest_price":    entry_price,
            "trailing_active":  False,
            "status":           "pending",
            "created_at":       current_timestamp()
        }

        pending_balance_ocos[:] = [
            x for x in pending_balance_ocos
            if not (
                x['cantidad_link'] == cantidad_link and
                x['trailing_pct'] == trailing_pct and
                x['fixed_sl'] == fixed_sl and
                x.get('activation_price') == activation_price
            )
        ]

    save_state()
    logger.info(f"OCO(wallet)#{internal_id} creada: {cantidad_link:.4f} LINK, trail={trailing_pct:.2f}%, SL@{fixed_sl}, Actv@{activation_price}")
    display_status()


def create_oco_when_balance_internal(cantidad_link, trailing_pct, fixed_sl, activation_price):
    create_oco_wallet_internal(cantidad_link, trailing_pct, fixed_sl, activation_price)


def protect_sl_internal(internal_id, shift_price, new_sl):
    pass


def enable_rebound_sl_internal(internal_id, rebound_pct, break_even_buffer):
    pass


def edit_oco_internal(internal_id,
                      new_trailing_pct=None,
                      new_fixed_sl=None,
                      new_activation_price=None,
                      new_rebound_pct=None,
                      new_break_even_buffer=None):
    """Permite editar los parámetros de un OCO ya creado."""
    with state_lock:
        ts = trailing_stops.get(internal_id)
        if not ts:
            raise ValueError(f"OCO {internal_id} no encontrada.")
        if new_trailing_pct is not None:
            ts['trailing_pct'] = new_trailing_pct
        if new_fixed_sl is not None:
            ts['fixed_sl'] = new_fixed_sl
        if new_activation_price is not None:
            ts['activation_price'] = new_activation_price
        if new_rebound_pct is not None:
            ts['rebound_pct'] = new_rebound_pct
        if new_break_even_buffer is not None:
            ts['break_even_buffer'] = new_break_even_buffer

    save_state()


def clean_console_internal():
    """
    Elimina de la lista de órdenes OC aquellas que ya estén CANCELED o FILLED,
    y de los trailing_stops las OCO cuya status no sea 'pending'.
    """
    global orders
    orders[:] = [o for o in orders if (o.get('status') or '').upper() == 'NEW']
    for oid in list(trailing_stops):
        if trailing_stops[oid].get('status') != 'pending':
            del trailing_stops[oid]


def clean_console_all_internal():
    """
    Purga toda la lista de OC y OCO (canceladas, ejecutadas o pendientes)
    y reinicia el contador interno order_id_counter a 1.
    """
    global orders, trailing_stops, pending_orders, pending_ocos, order_id_counter
    orders.clear()
    trailing_stops.clear()
    pending_orders.clear()
    pending_ocos.clear()
    order_id_counter = 1


def visual_oc_internal():
    """Muestra por texto las Órdenes OC en estado NEW, ordenadas por precio límite descendente."""
    with state_lock:
        ocs = [o for o in orders if (o.get('status') or '').upper() == 'NEW']
        if not ocs:
            logger.info("(sin órdenes OC activas)")
            return

        ocs.sort(key=lambda o: o.get('limit_price', 0), reverse=True)
        logger.info("Órdenes OC activas (precio límite descendente):")
        for o in ocs:
            price = fmt_float(o.get('limit_price'), 2)
            qty   = fmt_float(o.get('quantity'), 4)
            logger.info(f"ID{o['internal_id']}: Límite {price} – Qty {qty}")


def oco_info_internal(identifier):
    pass


# Carga persistencia al importar y guarda al salir
load_state()
atexit.register(save_state)
