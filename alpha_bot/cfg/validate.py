from __future__ import annotations

import os
from datetime import datetime, timezone
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)


def check_symbol(symbol: str) -> None:
    """
    Verifica que el símbolo exista consultando filtros del exchange.
    Lanza RuntimeError si no se puede validar.
    """
    from alpha_bot.adapters import backend as be

    try:
        filters = be.get_symbol_filters(symbol)
        if not filters:
            raise RuntimeError(f"Símbolo {symbol} no tiene filtros válidos.")
        logger.info(f"Símbolo {symbol} validado correctamente.")
    except Exception as e:
        msg = str(e)
        if "-2014" in msg or "-2015" in msg:
            logger.warning(f"No se pudo validar símbolo {symbol}: claves API inválidas. Omito validación.")
            return
        raise RuntimeError(f"Símbolo {symbol} inválido o no disponible: {e}") from e


def check_min_notional(symbol: str) -> None:
    """
    Loguea el minNotional detectado y la moneda de cotización.
    """
    from alpha_bot.adapters import backend as be

    try:
        filters = be.get_symbol_filters(symbol)
        min_not = filters.get("minNotional")
        if isinstance(min_not, dict):
            min_not_val = min_not.get("minNotional", 0.0)
        elif isinstance(min_not, (int, float, str)):
            min_not_val = float(min_not)
        else:
            min_not_val = 0.0

        # Inferir moneda de cotización (asumimos USDT por defecto si termina en USDT)
        quote = "USDT" if symbol.upper().endswith("USDT") else "desconocida"

        logger.info(f"Símbolo {symbol}: minNotional={min_not_val} {quote}")
    except Exception as e:
        msg = str(e)
        if "-2014" in msg or "-2015" in msg:
            logger.warning(f"No se pudo obtener minNotional para {symbol}: claves API inválidas.")
            return
        logger.warning(f"No se pudo obtener minNotional para {symbol}: {e}")


def safety_check_limits(symbol: str, notional: float) -> None:
    """
    Verifica límites de seguridad antes de crear órdenes:
    - MAX_ORDER_NOTIONAL_USDT: notional máximo por orden.
    - MAX_DAILY_NOTIONAL_USDT: notional máximo acumulado en el día.
    - SYMBOL_WHITELIST: lista de símbolos permitidos (separados por coma).
    Lanza RuntimeError si se viola algún límite.
    """
    import state_manager as sm

    # 1) Whitelist de símbolos
    whitelist_str = os.getenv("SYMBOL_WHITELIST", "").strip()
    if whitelist_str:
        allowed = [s.strip().upper() for s in whitelist_str.split(",") if s.strip()]
        if symbol.upper() not in allowed:
            raise RuntimeError(
                f"Símbolo {symbol} no está en SYMBOL_WHITELIST={allowed}. "
                "Verificá la configuración antes de operar."
            )

    # 2) Límite por orden
    max_order_raw = os.getenv("MAX_ORDER_NOTIONAL_USDT", "").strip()
    try:
        limit = float(max_order_raw) if max_order_raw else 100.0
    except ValueError:
        logger.warning(f"MAX_ORDER_NOTIONAL_USDT inválido: {max_order_raw}, usando 100.0 por defecto")
        limit = 100.0
    if notional > limit:
        raise RuntimeError(
            f"Notional de orden {notional:.2f} USDT supera el límite MAX_ORDER_NOTIONAL_USDT={limit:.2f}. "
            "Ajustá el monto o aumentá el límite."
        )

    # 3) Límite diario acumulado
    max_daily = os.getenv("MAX_DAILY_NOTIONAL_USDT", "").strip()
    if max_daily:
        try:
            daily_limit = float(max_daily)
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

            with sm.state_lock:
                if not hasattr(sm, "daily_notional_date"):
                    sm.daily_notional_date = today
                    sm.daily_notional_used = 0.0

                # Reset si cambió el día
                if sm.daily_notional_date != today:
                    sm.daily_notional_date = today
                    sm.daily_notional_used = 0.0

                new_total = sm.daily_notional_used + notional
                if new_total > daily_limit:
                    raise RuntimeError(
                        f"Límite diario superado: usado {sm.daily_notional_used:.2f} + {notional:.2f} = {new_total:.2f} "
                        f"> MAX_DAILY_NOTIONAL_USDT={daily_limit:.2f}. "
                        "Esperá hasta mañana o aumentá el límite."
                    )

                # Acumular consumo (se confirma al registrar la orden en order_manager)
                sm.daily_notional_used = new_total

        except ValueError:
            logger.warning(f"MAX_DAILY_NOTIONAL_USDT inválido: {max_daily}")

