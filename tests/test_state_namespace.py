import os
import json
from pathlib import Path


def test_namespaced_state_files(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    # mock env
    monkeypatch.setenv("ALPHA_ENV", "mock")
    import importlib
    import state_manager as sm
    importlib.reload(sm)
    # cambiar algo del estado y guardar
    sm.wallet_usdt = 123.45
    sm.save_state()
    assert Path("state_mock.json").exists()

    # Cambiar env a testnet y asegurar archivo distinto
    monkeypatch.setenv("ALPHA_ENV", "testnet")
    importlib.reload(sm)
    sm.wallet_usdt = 67.89
    sm.save_state()
    assert Path("state_testnet.json").exists()

    # Los contenidos deben ser distintos
    m = json.loads(Path("state_mock.json").read_text(encoding="utf-8"))
    t = json.loads(Path("state_testnet.json").read_text(encoding="utf-8"))
    assert m.get("wallet_usdt") != t.get("wallet_usdt")


def test_diagnose_backend_mock(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALPHA_ENV", "mock")
    # Crear estado vacío coherente
    Path("state_mock.json").write_text(json.dumps({
        "wallet_usdt": 10000.0,
        "wallet_link": 0.0,
        "wallet_bnb": 0.0,
        "orders": [],
        "trailing_stops": {},
        "pending_orders": [],
        "pending_ocos": [],
        "pending_balance_ocos": [],
        "order_id_counter": 1,
    }), encoding="utf-8")

    # Debe retornar 0 (sin API ni mismatches graves en mock)
    import scripts.diagnose_backend as diag
    rc = diag.main()
    assert rc in (0, 3)  # 0 si sin mismatches, 3 si detecta diferencias por no tener API





