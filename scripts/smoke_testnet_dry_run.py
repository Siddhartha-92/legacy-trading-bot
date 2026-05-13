import os
import sys


def main() -> None:
    os.environ["ALPHA_ENV"] = "testnet"
    os.environ["DRY_RUN"] = "1"
    os.environ["HEADLESS"] = "1"

    from alpha_bot.adapters import backend as be
    import state_manager as sm
    from order_manager import create_oc, create_oco_wallet

    # Reset estado local (no tocamos testnet real)
    with sm.state_lock:
        sm.orders.clear()
        sm.trailing_stops.clear()
        sm.pending_orders.clear()
        sm.pending_ocos.clear()
        sm.pending_balance_ocos.clear()
        sm.order_id_counter = 1
        sm.wallet_usdt = 10_000.0
        sm.wallet_locked_usdt = 0.0
        sm.wallet_link = 0.0
        sm.wallet_locked_link = 0.0
    sm.save_state()

    print("[dry_run_smoke] ALPHA_ENV=testnet DRY_RUN=1")

    # Leer precio real de testnet (lectura sí se permite)
    try:
        price = be.get_price("LINKUSDT")
        print(f"[dry_run_smoke] precio spot real en testnet: {price}")
    except Exception as e:
        print(f"[dry_run_smoke] advertencia obteniendo precio: {e}")
        price = 20.0

    # Crear OC (envío simulado)
    print("[dry_run_smoke] create_oc 20.0 100")
    create_oc(20.0, 100.0)

    # Verificar que quedó registrada localmente
    with sm.state_lock:
        if not sm.orders:
            print("SMOKE TESTNET DRY_RUN FAIL: no se registró la OC")
            sys.exit(1)
        last_oc = sm.orders[-1]
        if (last_oc.get("status") or "").upper() != "FILLED":
            print(f"SMOKE TESTNET DRY_RUN FAIL: OC no FILLED (status={last_oc.get('status')})")
            sys.exit(1)

    # Acreditar LINK localmente para poder crear OCO wallet
    with sm.state_lock:
        sm.wallet_link = 5.0
    sm.save_state()

    # Crear OCO wallet (simulada)
    print("[dry_run_smoke] create_oco_wallet 5.0 2.0 19.0")
    create_oco_wallet(5.0, 2.0, 19.0)

    with sm.state_lock:
        if not sm.trailing_stops:
            print("SMOKE TESTNET DRY_RUN FAIL: no se registró la OCO")
            sys.exit(1)

    print("SMOKE TESTNET DRY_RUN PASS")
    sys.exit(0)


if __name__ == "__main__":
    main()

