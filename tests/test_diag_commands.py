# tests/test_diag_commands.py
import json
from alpha_bot.commands import main as commands_main


def _run_cmd(argv):
    from io import StringIO
    import importlib
    import sys

    old = sys.stdout
    try:
        buf = StringIO()
        sys.stdout = buf
        code = commands_main(argv)
        out = buf.getvalue()
    finally:
        sys.stdout = old
        # Limpiar módulos críticos para que otros tests detecten ALPHA_ENV fresco
        for name in (
            "alpha_bot.adapters.backend",
            "alpha_bot.adapters.market_data",
        ):
            if name in sys.modules:
                del sys.modules[name]
        # Forzar limpieza del impl cache para evitar residuos del backend papel/mock
        if "alpha_bot.adapters.mock_paper" in sys.modules:
            importlib.reload(sys.modules["alpha_bot.adapters.mock_paper"])
    return code, out


def test_diag_data_output():
    code, out = _run_cmd(["diag", "data"])
    assert code == 0
    doc = json.loads(out)
    assert "cache" in doc and isinstance(doc["cache"], dict)
    assert "last_poll_error" in doc
    assert "ok" in doc


def test_diag_book_output():
    code, out = _run_cmd(["diag", "book", "BTCUSDT"])
    assert code == 0
    doc = json.loads(out)
    assert "symbol" in doc
    # Si market_data tiene fallback, habrá bid/ask/mid; si no, al menos 'error'
    if "error" not in doc:
        assert all(k in doc for k in ("bid", "ask", "mid"))

