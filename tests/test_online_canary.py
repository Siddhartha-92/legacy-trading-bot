import os, json, subprocess, sys, pytest

online = os.environ.get("ONLINE") == "1"

@pytest.mark.skipif(not online, reason="ONLINE!=1")
def test_live_canary_script_runs():
    env = os.environ.copy()
    env.update({
        "ALPHA_ENV": "live",
        "DRY_RUN": "0",
        "LIVE_ALLOW_TRADE": "0",  # bloqueado por defecto
        "PYTHONUTF8": "1",
    })
    # Debe bloquearse con mensaje claro (sin crashear)
    p = subprocess.run([sys.executable, "scripts/live_canary.py", "--symbol", "BTCUSDT", "--qty", "0.0001"], capture_output=True, text=True, env=env)
    assert p.returncode == 0
    out = p.stdout.strip()
    assert "blocked" in out.lower() or "Live trade bloqueado" in out

# Nota: si quisieras probar una orden real, pon ONLINE=1 y LIVE_ALLOW_TRADE=1 a mano.

