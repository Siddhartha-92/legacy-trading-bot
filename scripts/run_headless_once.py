import os
import sys
import threading
import time


def main() -> None:
    # 1) Configurar HEADLESS y respetar ALPHA_ENV
    alpha_env = (os.environ.get("ALPHA_ENV") or "").strip().lower() or "mock"
    os.environ["HEADLESS"] = "1"
    print(f"[runner] ALPHA_ENV={alpha_env} (HEADLESS=1)")

    # 2) Importar main (esto lanza hilos según su lógica)
    import main as legacy_main  # noqa: F401

    # 3) Mini status cada 5s por ~25s
    from config import config
    from alpha_bot.adapters import backend as be
    import state_manager as sm

    symbol = config.get("symbol", "LINKUSDT")
    start = time.time()
    last_log = 0.0
    duration = int(os.getenv("RUNNER_DURATION_SEC", "25"))
    print_interval = 5

    try:
        while time.time() - start < duration:
            now = time.time()
            if now - last_log >= print_interval:
                try:
                    price = be.get_price(symbol)
                except Exception as e:
                    price = None
                try:
                    opens = be.get_open_orders(symbol)
                    n_open = len(opens or [])
                except Exception:
                    n_open = -1
                print(f"[runner] t={int(now-start)}s price={price} open_orders={n_open}")
                last_log = now
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("[runner] interrupted")
    finally:
        try:
            sm.save_state()
        except Exception:
            pass
        print("[runner] done.")
        # Los hilos en main son daemon=True; el proceso debería terminar solo
        # Si algo quedara vivo, aplicar sys.exit como fallback
        sys.exit(0)


if __name__ == "__main__":
    main()





