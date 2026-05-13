import os
from urllib.parse import urlparse

try:
    from dotenv import load_dotenv  # pip install python-dotenv
except Exception:  # fallback si no está instalado
    load_dotenv = None

_EXPECTED_MARKERS = {
    "testnet": "TESTNET_OK_V1",
    "live":    "LIVE_OK_V1",
    "paper":   "PAPER_OK_V1",
}

def _load_env_file():
    """
    Prioridad de carga:
    1) DOTENV_PATH si viene seteado (p.ej. Keys_testnet.env)
    2) Keys_{ALPHA_ENV}.env si existe
    3) Keys.env (genérico)
    """
    env_name = os.getenv("ALPHA_ENV")  # puede venir del sistema/CI
    candidate_paths = []

    # 1) ruta explícita
    if os.getenv("DOTENV_PATH"):
        candidate_paths.append(os.getenv("DOTENV_PATH"))

    # 2) por ALPHA_ENV
    if env_name:
        candidate_paths.append(f"Keys_{env_name}.env")

    # 3) genérico
    candidate_paths.append("Keys.env")

    for p in candidate_paths:
        if os.path.exists(p) and load_dotenv:
            load_dotenv(dotenv_path=p, override=True)
            return p
    return None

# --- pega esto en alpha_bot/cfg/env.py, reemplazando load_config() completo ---

import os
from pathlib import Path

def _load_dotenv_file(path: str | None) -> dict[str, str]:
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    data: dict[str, str] = {}
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data

_CFG: dict[str, str] | None = None

def load_config() -> dict[str, str]:
    """Carga configuración combinando .env (si DOTENV_PATH está) + os.environ.
    Siempre garantiza 'env' y 'symbol'. Lanza si el marker no coincide.
    """
    global _CFG
    if _CFG is not None:
        return _CFG

    dotenv_path = os.getenv("DOTENV_PATH")
    env_file = _load_dotenv_file(dotenv_path)
    env = {**env_file, **os.environ}

    alpha_env = (env.get("ALPHA_ENV") or env.get("ENV") or "").lower().strip()
    alpha_marker = env.get("ALPHA_ENV_MARKER", "").strip()

    # símbolo: intenta .env, luego config.py (si existe), luego default
    symbol = (env.get("SYMBOL") or "").strip().upper()
    if not symbol:
        try:
            from config import config as _external_config  # type: ignore
            symbol = str(_external_config.get("symbol", "")).strip().upper()
        except Exception:
            symbol = ""
    if not symbol:
        symbol = "LINKUSDT"

    if alpha_env not in {"paper", "testnet", "live", "mock"}:
        raise RuntimeError("[ENV] ALPHA_ENV inválido. Usa paper | testnet | live | mock.")

    if alpha_env == "paper" and alpha_marker != "PAPER_OK_V1":
        raise RuntimeError("[ENV] Marker inválido para 'paper'. Esperado PAPER_OK_V1.")
    if alpha_env == "testnet" and alpha_marker != "TESTNET_OK_V1":
        raise RuntimeError("[ENV] Marker inválido para 'testnet'. Esperado TESTNET_OK_V1.")
    # Para 'mock' no exigimos marker

    _CFG = {
        "env": alpha_env,
        "symbol": symbol,

        # testnet (se ignoran en live/paper si tu adapter no los usa)
        "BINANCE_TESTNET_BASE_URL": env.get("BINANCE_TESTNET_BASE_URL", ""),
        "BINANCE_TESTNET_WS_STREAM": env.get("BINANCE_TESTNET_WS_STREAM", ""),
        "BINANCE_TESTNET_WS_API": env.get("BINANCE_TESTNET_WS_API", ""),
        "BINANCE_TESTNET_API_KEY": env.get("BINANCE_TESTNET_API_KEY", ""),
        "BINANCE_TESTNET_API_SECRET": env.get("BINANCE_TESTNET_API_SECRET", ""),
        "BINANCE_TESTNET_SIG_ALGO": env.get("BINANCE_TESTNET_SIG_ALGO", "hmac"),
    }
    return _CFG


    # TODO: live/paper configs análogas
    return conf
