# File: console_interface.py
import os
from decimal import Decimal, ROUND_DOWN

import state_manager as sm
from alpha_bot.adapters import backend as be
from config import config as _cfg
from alpha_bot.logging_setup import get_logger

from alpha_bot.adapters.backend import (
    set_price as paper_set_price,
)
from display_manager import display_status

logger = get_logger(__name__)

# Autocompletado opcional con prompt_toolkit
try:
    from prompt_toolkit import PromptSession  # type: ignore
    from prompt_toolkit.completion import WordCompleter  # type: ignore

    _HAS_PT = True
except Exception:
    _HAS_PT = False

_COMMANDS = [
    # compras / ventas
    "create_oc",
    "create_oc_oco",
    "create_oco_wallet",
    "create_oco_when_balance",
    "create_oco_filled",
    # scheduling
    "schedule_oc",
    "schedule_oc_oco",
    # edición / protección
    "edit_oco",
    "protect_sl",
    "enable_rebound_sl",
    # cancelaciones
    "cancel_oc",
    "cancel_oco",
    "cancel_oc_all",
    "cancel_oco_all",
    "cancel_scheduled",
    "cancel_scheduled_oc",
    "cancel_scheduled_oco",
    # utilidades
    "clean_console",
    "clean_console_all",
    "visual_oc",
    "pending_orders_info",
    "oco_info",
    "piramide",
    "status",
    "s",
    "paper_set_price",
    "paper_reset_wallet",
    "dryrun",
    "whoami",
    "balance_sync",
    "balance_diff",
    # diagnóstico
    "diag",
    # ayuda/salida
    "help",
    "exit",
]


def _get_help_text() -> str:
    return (
        "\n=== ÓRDENES DE COMPRA ===\n"
        "  create_oc <precio_limite> <monto_usdt>\n"
        "    Ej.: create_oc 20.00 100\n\n"
        "  create_oc_oco <precio_limite> <monto_usdt> <trailing_pct> <fixed_sl> [activation_price]\n"
        "    Ej.: create_oc_oco 20.00 100 2.0 19.00 21.00\n\n"
        "  schedule_oc <precio_limite> <monto_usdt>\n"
        "  schedule_oc_oco <precio_limite> <monto_usdt> <trailing_pct> <fixed_sl> [activation_price]\n"
        "  create_oco_when_balance <cantidad_link> <trailing_pct> <fixed_sl> <activation_price>\n\n"
        "=== VENTAS (OC FILLED) ===\n"
        "  create_oco_filled <internal_id> <trailing_pct> <fixed_sl> [activation_price]\n\n"
        "=== VENTAS (WALLET) ===\n"
        "  create_oco_wallet <cantidad_link> <trailing_pct> <fixed_sl> [activation_price]\n"
        "    Ej.: create_oco_wallet 5.0 2.0 19.00\n\n"
        "=== EXPERIMENTAL ===\n"
        "  protect_sl <internal_id> <shift_price> <new_sl>\n"
        "  enable_rebound_sl <internal_id> <rebound_pct> <break_even_buffer>\n\n"
        "=== EDICIÓN ===\n"
        "  edit_oco <internal_id> [new_trailing_pct] [new_fixed_sl] [new_activation_price] [new_rebound_pct] [new_break_even_buffer]\n\n"
        "=== CANCELACIÓN ===\n"
        "  cancel_oc <internal_id>\n"
        "  cancel_oco <internal_id>\n"
        "  cancel_oc_all\n"
        "  cancel_oco_all\n"
        "  cancel_scheduled\n"
        "  cancel_scheduled_oc\n"
        "  cancel_scheduled_oco\n\n"
        "=== UTILIDADES ===\n"
        "  clean_console\n"
        "  clean_console_all\n"
        "  paper_set_price <price>\n"
        "  paper_reset_wallet [usdt] [link]\n"
        "  visual_oc\n"
        "  pending_orders_info\n"
        "  oco_info <identifier>\n"
        "  diag price - Diagnóstico de precio (cache, highs/lows)\n"
        "  diag book - Book ticker (bid/ask/mid)\n"
        "  diag oco <id> - Dump de OCO por ID\n"
        "  piramide\n"
        "  status (o 's')\n\n"
        "=== DRY RUN ===\n"
        "  dryrun on|off   (activa/desactiva DRY_RUN para próximos envíos)\n"
        "    Ej.: dryrun on\n\n"
        "=== AYUDA / SALIDA ===\n"
        "  help\n"
        "  exit\n"
    )


from order_manager import (
    cancel_oc,
    cancel_oc_all,
    cancel_oco,
    cancel_oco_all,
    cancel_scheduled,
    cancel_scheduled_oc,
    cancel_scheduled_oco,
    clean_console,
    clean_console_all,
    create_oc,  # usado en PAPER
    create_oc_oco,  # usado en PAPER
    create_oco_filled,
    create_oco_wallet,
    create_oco_when_balance,
    edit_oco,
    enable_rebound_sl,
    oco_info,
    pending_orders_info,
    piramide,
    protect_sl,
    schedule_oc,
    schedule_oc_oco,
    visual_oc,
)


def _q(value: float, quantum: float) -> Decimal:
    """Quantize value to quantum using ROUND_DOWN and return Decimal."""
    return Decimal(str(value)).quantize(Decimal(str(quantum)), rounding=ROUND_DOWN)


def _apply_symbol_filters(price: float, qty: float, symbol: str):
    """
    Ajusta price/qty según filtros del símbolo y devuelve (price_str, qty_str, ok, motivo).
    """
    f = be.get_symbol_filters(symbol)
    price_filter = f.get("price", {}) or {}
    lot_filter = f.get("lot", {}) or {}
    min_notional = f.get("minNotional", {}) or {}

    tick = float(price_filter.get("tickSize") or 0.01)
    step = float(lot_filter.get("stepSize") or 0.01)
    minQty = float(lot_filter.get("minQty") or 0.0)
    minNot = float(min_notional.get("minNotional") or 0.0)

    q_price = _q(price, tick)
    q_qty = _q(qty, step)

    # En algunos casos, al quantizar qty puede bajar de minQty
    if minQty and q_qty < Decimal(str(minQty)):
        q_qty = Decimal(str(minQty))

    # Validar minNotional si corresponde
    notional = q_price * q_qty
    if minNot and notional < Decimal(str(minNot)):
        # Intentar subir qty al mínimo notional (redondeando a step)
        needed = (Decimal(str(minNot)) / q_price)
        # ROUND_DOWN para no pasarnos de step
        needed_q = needed.quantize(Decimal(str(step)), rounding=ROUND_DOWN)
        if needed_q < Decimal(str(minQty)):
            needed_q = Decimal(str(minQty))
        q_qty = needed_q
        notional = q_price * q_qty
        if notional < Decimal(str(minNot)):
            return (None, None, False, f"notional {notional} < minNotional {minNot}")

    return (str(q_price), str(q_qty), True, "")


def console_interface():
    logger.info("Escribí 'help' para ver comandos disponibles.")

    # Sesión con autocompletado si prompt_toolkit está presente
    session = None
    completer = None
    if _HAS_PT:
        completer = WordCompleter(_COMMANDS, ignore_case=True)
        session = PromptSession()

    while True:
        try:
            if session and completer:
                cmd = session.prompt(">> ", completer=completer, complete_while_typing=True).strip()
            else:
                cmd = input(">> ").strip()
        except EOFError:
            logger.info("STDIN cerrado; saliendo de la consola…")
            break
        if not cmd:
            continue
        parts = cmd.split()
        cmd0 = parts[0].lower()
        args = parts[1:]

        try:
            if cmd0 == "help":
                logger.info(_get_help_text())

            # ------- API-first para Testnet/Live; PAPER usa la ruta existente -------
            elif cmd0 == "create_oc":
                if len(args) < 2:
                    logger.info("Uso: create_oc <precio_limite> <monto_usdt>")
                    display_status()
                    continue
                limit = float(args[0])
                usdt = float(args[1])

                symbol = _cfg["symbol"]
                # qty bruta
                raw_qty = usdt / limit if limit > 0 else 0.0

                # aplicar filtros y enviar
                p_str, q_str, ok, why = _apply_symbol_filters(price=limit, qty=raw_qty, symbol=symbol)
                if not ok:
                    logger.warning(f"create_oc: no cumple filtros: {why}")
                else:
                    try:
                        resp = be.send_limit_buy(symbol=symbol, quantity=q_str, price=p_str)
                        order_id = resp.get("orderId") or resp.get("order_id") or "?"
                        # registrar localmente
                        sm.register_new_oc(
                            binance_id=order_id,
                            limit_price=float(p_str),
                            usdt_invest=usdt,
                            quantity=float(q_str),
                            reserved_for_oco=False,
                        )
                        logger.info(f"OC creada en API. orderId={order_id}, limit={p_str}, qty={q_str}")
                    except Exception as e:
                        logger.error(f"Error al crear OC: {e}")

                display_status()

            # ------- API-first + reserva OCO al fill (para Testnet/Live) -------
            elif cmd0 == "create_oc_oco":
                limit = float(args[0])
                usdt = float(args[1])
                t_pct = float(args[2])
                f_sl = float(args[3])
                actv = float(args[4]) if len(args) > 4 else None

                symbol = _cfg["symbol"]
                raw_qty = usdt / limit if limit > 0 else 0.0

                p_str, q_str, ok, why = _apply_symbol_filters(price=limit, qty=raw_qty, symbol=symbol)
                if not ok:
                    logger.warning(f"create_oc_oco: no cumple filtros: {why}")
                else:
                    try:
                        resp = be.send_limit_buy(symbol=symbol, quantity=q_str, price=p_str)
                        order_id = resp.get("orderId") or resp.get("order_id") or "?"

                        # registrar con "reserva OCO al FILLED"
                        from utils import current_timestamp

                        with sm.state_lock:
                            iid = sm.order_id_counter
                            sm.order_id_counter += 1
                            sm.orders.append(
                                {
                                    "internal_id": iid,
                                    "binance_id": order_id,
                                    "status": "NEW",
                                    "limit_price": float(p_str),
                                    "usdt_invest": float(usdt),
                                    "quantity": float(q_str),
                                    "created_at": current_timestamp(),
                                    "filled_at": None,
                                    "reservation": {
                                        "kind": "oco_on_fill",
                                        "params": {
                                            "trailing_pct": t_pct,
                                            "fixed_sl": f_sl,
                                            "activation_price": actv,
                                        },
                                    },
                                    "reserved_for_oco": True,
                                }
                            )
                        sm.save_state()
                        logger.info(f"OC+reserva OCO creada en API. orderId={order_id}, limit={p_str}, qty={q_str}")
                    except Exception as e:
                        logger.error(f"Error al crear OC+OCO: {e}")

                display_status()

            elif cmd0 == "schedule_oc":
                schedule_oc(float(args[0]), float(args[1]))

            elif cmd0 == "schedule_oc_oco":
                schedule_oc_oco(
                    float(args[0]),
                    float(args[1]),
                    float(args[2]),
                    float(args[3]),
                    float(args[4]) if len(args) > 4 else None,
                )

            elif cmd0 == "create_oco_filled":
                create_oco_filled(
                    int(args[0]),
                    float(args[1]),
                    float(args[2]),
                    float(args[3]) if len(args) > 3 else None,
                )

            elif cmd0 == "create_oco_wallet":
                create_oco_wallet(
                    float(args[0]),
                    float(args[1]),
                    float(args[2]),
                    float(args[3]) if len(args) > 3 else None,
                )

            elif cmd0 == "create_oco_when_balance":
                create_oco_when_balance(
                    float(args[0]),
                    float(args[1]),
                    float(args[2]),
                    float(args[3]),
                )

            elif cmd0 == "protect_sl":
                protect_sl(int(args[0]), float(args[1]), float(args[2]))

            elif cmd0 == "enable_rebound_sl":
                enable_rebound_sl(int(args[0]), float(args[1]), float(args[2]))

            elif cmd0 == "edit_oco":
                iid = int(args[0])
                rest = [float(x) for x in args[1:]]
                edit_oco(iid, *(rest + [None] * 5)[:5])

            elif cmd0 == "cancel_oc":
                cancel_oc(int(args[0]))

            elif cmd0 == "cancel_oco":
                cancel_oco(int(args[0]))

            elif cmd0 == "cancel_oc_all":
                cancel_oc_all()

            elif cmd0 == "cancel_oco_all":
                cancel_oco_all()

            elif cmd0 == "cancel_scheduled":
                cancel_scheduled()

            elif cmd0 == "cancel_scheduled_oc":
                cancel_scheduled_oc()

            elif cmd0 == "cancel_scheduled_oco":
                cancel_scheduled_oco()

            elif cmd0 == "clean_console":
                clean_console()

            elif cmd0 == "clean_console_all":
                clean_console_all()

            elif cmd0 == "visual_oc":
                visual_oc()

            elif cmd0 == "pending_orders_info":
                pending_orders_info()

            elif cmd0 == "oco_info":
                oco_info(int(args[0]))

            elif cmd0 == "piramide":
                piramide()

            elif cmd0 in ("status", "s"):  # alias
                # Si no hay precio, intentar poll_once para que no tengas que "calentar" a mano
                if getattr(sm, "current_price", None) is None:
                    try:
                        from price_manager import poll_once

                        poll_once(_cfg["symbol"])
                    except Exception as e:
                        logger.warning(f"status: poll_once falló: {e}")
                display_status()

            elif cmd0 == "diag":
                # diag price | diag book | diag oco <id>
                if len(args) == 0 or args[0] == "price":
                    # diag price - mostrar cache con highs y lows
                    try:
                        from price_manager import poll_once

                        # Intentar refrescar precio antes de mostrar
                        poll_once(_cfg["symbol"])
                    except Exception as e:
                        logger.warning(f"diag price: poll_once falló: {e}")

                    px = sm.current_price
                    kl = getattr(sm, "last_klines", []) or []

                    # Extraer lows y highs de las velas
                    lows = []
                    highs = []
                    if kl:
                        for k in kl[-5:]:
                            try:
                                highs.append(float(k[2]))  # HIGH
                                lows.append(float(k[3]))  # LOW
                            except Exception:
                                pass

                    if px is None:
                        px_str = "None"
                        api_str = "None"
                    else:
                        try:
                            v = float(px)
                            px_str = f"{v:.2f}"
                            api_str = f"{v:.2f}"
                        except Exception:
                            px_str = str(px)
                            api_str = str(px)

                    print(
                        f"price(cache)={px_str} | price(api)={api_str} | "
                        f"khigh5={highs} | klow5={lows}"
                    )

                elif args[0] == "book":
                    # diag book - mostrar book ticker (bid/ask/mid)
                    try:
                        from alpha_bot.adapters import market_data as md

                        bt = md.get_book_ticker(_cfg["symbol"])
                        bid = float(bt.get("bidPrice", 0))
                        ask = float(bt.get("askPrice", 0))
                        mid = (bid + ask) / 2.0 if bid > 0 and ask > 0 else 0.0
                        print(f"book: bid={bid:.5f} ask={ask:.5f} mid={mid:.5f}")
                    except Exception as e:
                        print(f"Error obteniendo book ticker: {e}")

                elif args[0] == "oco":
                    # diag oco <id>
                    if len(args) < 2:
                        print("Uso: diag oco <internal_id>")
                    else:
                        try:
                            oid = int(args[1])
                            with sm.state_lock:
                                oco = sm.trailing_stops.get(oid)
                                if not oco:
                                    print(f"OCO #{oid} no encontrada")
                                else:
                                    print(f"OCO #{oid}:")
                                    print(f"  status={oco.get('status')}")
                                    print(f"  highest={oco.get('highest_price')}")
                                    print(f"  trail_sl={oco.get('trail_sl')}")
                                    print(f"  fixed_sl={oco.get('fixed_sl')}")
                                    print(f"  activation={oco.get('activation_price')}")
                                    print(f"  trailing_active={oco.get('trailing_active')}")
                                    print(f"  qty={oco.get('quantity')}")
                        except ValueError:
                            print(f"ID inválido: {args[1]}")
                else:
                    print(f"Subcomando diag desconocido: {args[0]}")
                    print("Uso: diag price | diag oco <id>")

            elif cmd0 == "whoami":
                try:
                    from alpha_bot.adapters.backend import (
                        BACKEND,
                        get_account_balances,
                        get_key_fingerprint,
                    )

                    base_url = (
                        os.getenv("BINANCE_TESTNET_BASE_URL")
                        or os.getenv("BINANCE_LIVE_BASE_URL")
                        or "-"
                    )
                    fp = get_key_fingerprint()
                    bals = get_account_balances()
                    logger.info(
                        f"Identidad: BACKEND={BACKEND} ALPHA_ENV={os.getenv('ALPHA_ENV','')} base={base_url} fp={fp}"
                    )
                    if not bals:
                        logger.info("Balances API: (vacío o 0)")
                    else:
                        logger.info("Balances API:")
                        for a, v in bals.items():
                            logger.info(f"  {a}: {v}")
                except Exception as e:
                    msg = str(e)
                    if "-2014" in msg or "-2015" in msg:
                        logger.warning("API keys inválidas (-2014/-2015)")
                    else:
                        logger.warning(f"whoami error: {e}")

            elif cmd0 == "balance_sync":
                try:
                    from alpha_bot.adapters.backend import get_account_balances

                    bals = get_account_balances()
                    with sm.state_lock:
                        sm.wallet_usdt = float(bals.get("USDT", sm.wallet_usdt))
                        sm.wallet_link = float(bals.get("LINK", sm.wallet_link))
                        if hasattr(sm, "wallet_bnb"):
                            sm.wallet_bnb = float(
                                bals.get("BNB", getattr(sm, "wallet_bnb", 0.0))
                            )
                    sm.save_state()
                    logger.info("Balances sincronizados desde la API (free).")
                except Exception as e:
                    logger.warning(f"balance_sync error: {e}")

            elif cmd0 == "balance_diff":
                try:
                    from alpha_bot.adapters.backend import get_account_balances

                    bals = get_account_balances()
                    diffs = []
                    with sm.state_lock:
                        local = {"USDT": sm.wallet_usdt, "LINK": sm.wallet_link}
                        if hasattr(sm, "wallet_bnb"):
                            local["BNB"] = sm.wallet_bnb
                    assets = set(list(local.keys()) + list(bals.keys()))
                    for a in sorted(assets):
                        lv = float(local.get(a, 0.0))
                        rv = float(bals.get(a, 0.0))
                        if abs(lv - rv) > 1e-8:
                            diffs.append((a, lv, rv))
                    if not diffs:
                        logger.info("BalanceDiff: OK (sin diferencias)")
                    else:
                        logger.info("BalanceDiff: MISMATCH")
                        for a, lv, rv in diffs:
                            logger.info(f"  {a}: local={lv} api={rv}")
                except Exception as e:
                    logger.warning(f"balance_diff error: {e}")

            elif cmd0 == "paper_set_price":
                if not args:
                    logger.info("Uso: paper_set_price <price>")
                else:
                    try:
                        p = float(args[0])
                        paper_set_price(p)
                        logger.info(f"Precio PAPER seteado a {p}")
                    except Exception as e:
                        logger.error(f"Error paper_set_price: {e}")

            elif cmd0 == "paper_reset_wallet":
                try:
                    usdt = float(args[0]) if len(args) >= 1 else None
                    link = float(args[1]) if len(args) >= 2 else None
                    sm.reset_paper_wallet(usdt, link)
                except Exception as e:
                    logger.error(f"Error paper_reset_wallet: {e}")

            elif cmd0 == "dryrun":
                if not args:
                    logger.info("Uso: dryrun on|off")
                else:
                    val = args[0].lower()
                    if val in ("on", "off"):
                        if os.getenv("HEADLESS", "0") == "1":
                            logger.info(
                                "HEADLESS=1: comando 'dryrun' no aplica en modo headless."
                            )
                        else:
                            os.environ["DRY_RUN"] = "1" if val == "on" else "0"
                            logger.info(f"DRY_RUN seteado a {os.environ['DRY_RUN']}")
                    else:
                        logger.info("Uso: dryrun on|off")

            elif cmd0 == "exit":
                logger.info("Deteniendo bot…")
                break

            else:
                logger.info(
                    "Comando no reconocido. Escribí 'help' para ver la lista de comandos."
                )

        except Exception as err:
            logger.error(f"Error procesando comando: {err}")
        finally:
            # ¡OJO! No re-importes save_state adentro de ningún bloque, para que no se vuelva local.
            sm.save_state()


def main() -> None:
    console_interface()


if __name__ == "__main__":
    main()
