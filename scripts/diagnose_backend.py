from __future__ import annotations
import os
import json
import sys
from pathlib import Path
from alpha_bot.logging_setup import get_logger

logger = get_logger(__name__)


def verify_testnet_connection() -> int:
    """Verifica conexión a Binance Testnet.
    Exit codes: 0 OK, 2 claves inválidas, 3 error inesperado.
    """
    # Forzar env testnet
    os.environ["ALPHA_ENV"] = "testnet"
    from alpha_bot.bootstrap_env import load_env
    load_env()
    
    try:
        from alpha_bot.adapters import backend as be
        bals = be.get_account_balances()
        if bals:
            print(f"[OK] Conexion testnet OK. Balances: {bals}")
            return 0
        else:
            print("[OK] Conexion testnet OK (sin balances >0)")
            return 0
    except Exception as e:
        msg = str(e)
        if "-2014" in msg or "-2015" in msg:
            print(f"[WARN] Claves invalidas o sin permisos: {msg}")
            return 2
        else:
            import traceback
            print(f"[ERROR] Error inesperado: {e}")
            traceback.print_exc(limit=3)
            return 3


def main() -> int:
    # Primero cargar .env
    from alpha_bot.bootstrap_env import load_env
    load_env()
    
    import sys
    import site
    logger.info(f"Python: {sys.executable}")
    logger.info(f"Site packages: {site.getsitepackages()}")
    
    env = (os.getenv("ALPHA_ENV", "mock") or "mock").lower()
    backend = None
    try:
        from alpha_bot.adapters import backend as be
        backend = be.BACKEND
    except Exception:
        backend = "-"
    logger.info(f"Diagnóstico: env={env} BACKEND={backend} DRY_RUN={os.getenv('DRY_RUN','0')} USE_WS={os.getenv('USE_WS','0')}")
    
    # Verificar funciones requeridas del backend
    try:
        from alpha_bot.adapters import backend as be
        required_funcs = ["get_klines", "get_account_balances", "get_key_fingerprint"]
        missing = []
        for fname in required_funcs:
            if not hasattr(be, fname) or not callable(getattr(be, fname)):
                missing.append(fname)
        
        if missing:
            logger.warning(f"WARN: Faltan funciones en backend: {', '.join(missing)}")
            return 3
        else:
            logger.info("✓ Backend expone todas las funciones requeridas")
    except Exception as e:
        logger.warning(f"WARN: Error verificando funciones del backend: {e}")
        return 3

    # Balances API
    api_bals = {}
    try:
        from alpha_bot.adapters.backend import get_account_balances
        api_bals = get_account_balances()
    except Exception as e:
        msg = str(e)
        if "-2014" in msg or "-2015" in msg:
            logger.error("API inválida (-2014/-2015)")
            return 2
        # En mock/paper sin API real, no hay balances; no es error
        if backend in ("mock", "paper"):
            logger.info("Mock/paper sin API real; balances API vacíos (esperado)")
        else:
            logger.warning(f"Error consultando balances: {e}")

    if api_bals:
        logger.info("Balances API (free>0):")
        for a, v in api_bals.items():
            logger.info(f"  {a}: {v}")
    else:
        logger.info("Balances API: (vacío o sin assets >0)")

    # Estado local namespaced
    state_path = Path(f"state_{env}.json")
    if not state_path.exists():
        logger.warning(f"Estado local no encontrado para env={env}: {state_path}")
    try:
        data = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    except Exception as e:
        logger.error(f"No pude leer estado local: {e}")
        return 4

    local = {
        "USDT": float(data.get("wallet_usdt", 0.0) or 0.0),
        "LINK": float(data.get("wallet_link", 0.0) or 0.0),
        "BNB": float(data.get("wallet_bnb", 0.0) or 0.0),
    }
    logger.info("Balances locales (free):")
    for a, v in local.items():
        logger.info(f"  {a}: {v}")

    # Anomalías (solo si hay API)
    anomalies = False
    if backend not in ("mock", "paper") and api_bals:
        for a in set(list(local.keys()) + list(api_bals.keys())):
            lv = float(local.get(a, 0.0))
            rv = float(api_bals.get(a, 0.0))
            if abs(lv - rv) > 1e-8:
                anomalies = True
                logger.warning(f"Mismatch {a}: local={lv} api={rv}")
    # bloqueos negativos
    try:
        blocked_usdt = float(data.get("wallet_locked_usdt", 0.0) or 0.0)
        blocked_link = float(data.get("wallet_locked_link", 0.0) or 0.0)
        if blocked_usdt < -1e-12 or blocked_link < -1e-12:
            anomalies = True
            logger.warning("Bloqueos negativos detectados")
    except Exception:
        pass

    if anomalies:
        return 3
    return 0


if __name__ == "__main__":
    import sys
    if "--verify-testnet" in sys.argv:
        raise SystemExit(verify_testnet_connection())
    raise SystemExit(main())


