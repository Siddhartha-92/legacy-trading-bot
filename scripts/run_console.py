# scripts/run_console.py
import importlib
import inspect
import os
import sys
import traceback

from dotenv import load_dotenv

# Cargar .env local (si existe) sin pisar lo que ya venga del entorno
load_dotenv(".env", override=False)

# Cargar DOTENV_PATH explícito (Keys_live.env / Keys_testnet.env, etc.)
_dotenv_path = os.getenv("DOTENV_PATH")
if _dotenv_path:
    load_dotenv(_dotenv_path, override=True)

# Sincronizar TESTNET / BINANCE_TESTNET si alguna está seteada
if "TESTNET" in os.environ and "BINANCE_TESTNET" not in os.environ:
    os.environ["BINANCE_TESTNET"] = os.environ["TESTNET"]
elif "BINANCE_TESTNET" in os.environ and "TESTNET" not in os.environ:
    os.environ["TESTNET"] = os.environ["BINANCE_TESTNET"]

# Defaults seguros si no están seteadas
os.environ.setdefault("READ_ONLY", "1")
os.environ.setdefault("BINANCE_TESTNET", "1")
os.environ.setdefault("BACKEND", "paper")

# Si ALPHA_ENV=live, forzamos TESTNET=0 / BINANCE_TESTNET=0
if os.getenv("ALPHA_ENV", "paper").lower() == "live":
    os.environ["TESTNET"] = "0"
    os.environ["BINANCE_TESTNET"] = "0"


def launch():
    mod = importlib.import_module("console_interface")

    candidates = (
        "main", "run", "start", "repl", "console", "shell", "loop", "entrypoint"
    )

    for name in candidates:
        fn = getattr(mod, name, None)
        if callable(fn):
            print(
                f"[run_console] launching console_interface.{name}()  "
                f"(READ_ONLY={os.getenv('READ_ONLY')}, "
                f"TESTNET={os.getenv('BINANCE_TESTNET')}, "
                f"BACKEND={os.getenv('BACKEND')})"
            )
            try:
                ret = fn()
            except SystemExit:
                raise
            except Exception:
                traceback.print_exc()
                sys.exit(1)
            else:
                sys.exit(0 if ret is None else ret)

    # No encontramos punto de entrada: listamos funciones disponibles
    funcs = [n for n, o in mod.__dict__.items() if inspect.isfunction(o)]
    print("[run_console] No entrypoint function found in console_interface.")
    print("Funciones disponibles en console_interface:", funcs)
    sys.exit(1)


if __name__ == "__main__":
    launch()
