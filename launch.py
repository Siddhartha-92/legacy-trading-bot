from __future__ import annotations
import os
import subprocess
import sys
from pathlib import Path


def _ask(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        return ""


def _pick_interpreter() -> str:
    """Elige el mejor intérprete entre .venv, venv o sys.executable.
    Retorna path absoluto del ejecutable seleccionado.
    """
    candidates = []
    if Path(".venv/Scripts/python.exe").exists():
        candidates.append((".venv", str(Path(".venv/Scripts/python.exe").resolve())))
    if Path("venv/Scripts/python.exe").exists():
        candidates.append(("venv", str(Path("venv/Scripts/python.exe").resolve())))
    
    # Verificar cuál tiene binance
    for name, exe in candidates:
        try:
            proc = subprocess.run(
                [exe, "-c", "import sys; import importlib; importlib.import_module('binance'); print(sys.executable)"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                print(f"[pick] {name} tiene python-binance: {exe}")
                return exe
        except Exception:
            pass
    
    # Si ninguno tiene binance pero existen venvs, preferir .venv
    if candidates:
        chosen = candidates[0][1]
        print(f"[pick] usando {candidates[0][0]} (sin binance detectado aún): {chosen}")
        return chosen
    
    # Fallback: sys.executable actual
    print(f"[pick] sin venvs; usando sys.executable: {sys.executable}")
    return sys.executable


PY_EXE_SELECTED = _pick_interpreter()


def _check_binance_or_fail() -> bool:
    """Retorna True si python-binance está disponible en PY_EXE_SELECTED, False si falta."""
    import site
    print(f"[debug] sys.executable (launcher) = {sys.executable}")
    print(f"[debug] PY_EXE_SELECTED = {PY_EXE_SELECTED}")
    print(f"[debug] sys.path = {sys.path}")
    print(f"[debug] site-packages = {site.getsitepackages()}")
    
    try:
        proc = subprocess.run(
            [PY_EXE_SELECTED, "-c", "import binance; import inspect; print(inspect.getfile(binance))"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0:
            loc = proc.stdout.strip()
            print(f"[check] python-binance OK @ {loc}")
            return True
        else:
            print(f"[error] Falta el paquete 'python-binance' en {PY_EXE_SELECTED}")
            print(f"[hint] Instalalo con: \"{PY_EXE_SELECTED}\" -m pip install python-binance")
            return False
    except Exception as e:
        print(f"[error] No se pudo verificar binance: {e}")
        print(f"[hint] Instalalo con: \"{PY_EXE_SELECTED}\" -m pip install python-binance")
        return False


def _show_interpreters_diagnostics():
    """Muestra diagnóstico de intérpretes disponibles."""
    print("\n=== Diagnóstico de intérpretes ===")
    for name in [".venv", "venv"]:
        exe = Path(f"{name}/Scripts/python.exe")
        if exe.exists():
            try:
                proc = subprocess.run(
                    [str(exe), "-c", 
                     "import sys, pkgutil; print(sys.executable); print('binance:', any(m.name=='binance' for m in pkgutil.iter_modules()))"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if proc.returncode == 0:
                    print(f"{name}: {proc.stdout.strip()}")
            except Exception as e:
                print(f"{name}: error {e}")
        else:
            print(f"{name}: no existe")
    print(f"\nSeleccionado: {PY_EXE_SELECTED}")
    print("=" * 40 + "\n")


def main() -> int:
    print(f"[run] sys.executable (launcher) = {sys.executable}")
    print(f"[run] PY_EXE_SELECTED = {PY_EXE_SELECTED}")
    print("Seleccioná backend:")
    print("  1) MOCK")
    print("  2) TESTNET (DRY_RUN=1)")
    print("  3) TESTNET (DRY_RUN=0)")
    print("  4) LIVE   (DRY_RUN=1 recomendado)")
    print("  5) LIVE   (DRY_RUN=0)  <-- confirmación extra")
    print("  6) Mostrar diagnóstico de intérpretes")
    choice = _ask("> ").strip()

    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")

    if choice == "6":
        _show_interpreters_diagnostics()
        _ask("Presiona Enter para volver al menú...")
        return 0
    elif choice == "1":
        env["ALPHA_ENV"] = "mock"
        env["DRY_RUN"] = "0"
        env.setdefault("HEADLESS", "0")
    elif choice == "2":
        if not _check_binance_or_fail():
            print("Presiona Enter para volver al menú...")
            _ask("")
            return 0
        # Verificar conexión testnet
        print("[preflight] Verificando conexión a Binance Testnet...")
        ret = subprocess.run([PY_EXE_SELECTED, "-m", "scripts.diagnose_backend", "--verify-testnet"], 
                            capture_output=False).returncode
        if ret == 2:
            print("[WARN] Claves invalidas. Revisa .env.testnet o Keys_testnet.env")
            print("Presiona Enter para volver al menu...")
            _ask("")
            return 0
        elif ret == 3:
            print("[ERROR] Error inesperado en preflight. Revisa logs.")
        env["ALPHA_ENV"] = "testnet"
        env["DRY_RUN"] = "1"
        env.setdefault("HEADLESS", "0")
    elif choice == "3":
        if not _check_binance_or_fail():
            print("Presiona Enter para volver al menú...")
            _ask("")
            return 0
        # Verificar conexión testnet
        print("[preflight] Verificando conexión a Binance Testnet...")
        ret = subprocess.run([PY_EXE_SELECTED, "-m", "scripts.diagnose_backend", "--verify-testnet"], 
                            capture_output=False).returncode
        if ret == 2:
            print("[WARN] Claves invalidas. Revisa .env.testnet o Keys_testnet.env")
            print("Presiona Enter para volver al menu...")
            _ask("")
            return 0
        elif ret == 3:
            print("[ERROR] Error inesperado en preflight. Revisa logs.")
        env["ALPHA_ENV"] = "testnet"
        env["DRY_RUN"] = "0"
        env.setdefault("HEADLESS", "0")
    elif choice == "4":
        if not _check_binance_or_fail():
            print("Presiona Enter para volver al menú...")
            _ask("")
            return 0
        env["ALPHA_ENV"] = "live"
        env["DRY_RUN"] = "1"
        env.setdefault("HEADLESS", "0")
    elif choice == "5":
        if not _check_binance_or_fail():
            print("Presiona Enter para volver al menú...")
            _ask("")
            return 0
        confirm = _ask("Confirmar LIVE con DRY_RUN=0 (sí/si para continuar): ").strip().lower()
        if confirm not in ("sí", "si", "yes", "y"):
            print("Cancelado.")
            return 0
        env["ALPHA_ENV"] = "live"
        env["DRY_RUN"] = "0"
        env.setdefault("HEADLESS", "0")
    else:
        print("Opción inválida.")
        return 1

    print(f"Lanzando main.py con ALPHA_ENV={env.get('ALPHA_ENV')} DRY_RUN={env.get('DRY_RUN')}...")
    proc = subprocess.run([PY_EXE_SELECTED, "main.py"], env=env)
    print(f"main.py terminó con exit code {proc.returncode}")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())


