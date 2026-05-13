import os
import subprocess
import sys


def run(cmd: list[str], env: dict[str, str]) -> int:
    print(f"[ci] ejecutando: {' '.join(cmd)}")
    try:
        p = subprocess.run(cmd, env=env, capture_output=True, text=True)
        print(p.stdout, end="")
        if p.stderr:
            print(p.stderr, end="")
        return p.returncode
    except Exception as e:
        print(f"[ci] error ejecutando {' '.join(cmd)}: {e}")
        return 1


def main() -> None:
    env = os.environ.copy()
    env["ALPHA_ENV"] = "mock"
    env["HEADLESS"] = "1"

    results: list[tuple[str, int]] = []

    results.append(("smoke_mock", run([sys.executable, "-m", "scripts.smoke_mock"], env)))
    results.append(("smoke_commands_mock", run([sys.executable, "-m", "scripts.smoke_commands_mock"], env)))
    results.append(("pytest_precision", run([sys.executable, "-m", "pytest", "-q", "tests/test_precision.py"], env)))

    failed = [name for name, code in results if code != 0]
    print("\n[ci] resumen:")
    for name, code in results:
        status = "OK" if code == 0 else f"FAIL({code})"
        print(f"  - {name}: {status}")

    if failed:
        print(f"[ci] FALLÓ: {', '.join(failed)}")
        sys.exit(1)
    print("[ci] TODO OK")
    sys.exit(0)


if __name__ == "__main__":
    main()





