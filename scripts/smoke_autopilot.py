from __future__ import annotations
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def _ts() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def scan_logs_for_anomalies(stdout: str, stderr: str, bot_log_tail: str, scope: str = "stdout") -> tuple[int, int]:
    if scope == "none":
        text = (stdout or "") + "\n" + (stderr or "")
    elif scope == "full":
        text = "\n".join([stdout or "", stderr or "", bot_log_tail or ""]).upper()
    else:  # stdout
        text = (stdout or "") + "\n" + (stderr or "")
        text = text.upper()
    warnings = text.count("WARNING:")
    errors = text.count("ERROR:")
    return warnings, errors


def run_step(name: str, argv_list: list[str], env: dict, timeout_sec: int = 120, scan_scope: str = "stdout"):
    start = time.time()
    status = "PASS"
    stdout = stderr = ""
    reason = None
    warnings = errors = 0
    try:
        proc = subprocess.run(
            argv_list,
            capture_output=True,
            text=True,
            env=env,
            check=False,
            timeout=timeout_sec,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except FileNotFoundError:
        status = "SKIP"
        reason = "script not found"
    except subprocess.TimeoutExpired:
        status = "FAIL"
        reason = "timeout"

    # Tail de logs (opcional según scan_scope)
    bot_log_tail = ""
    if scan_scope == "full":
        try:
            log_path = Path("logs/bot.log")
            if log_path.exists():
                with log_path.open("r", encoding="utf-8", errors="ignore") as f:
                    lines = f.readlines()
                bot_log_tail = "".join(lines[-200:])
        except Exception:
            pass

    warnings, errors = scan_logs_for_anomalies(stdout, stderr, bot_log_tail, scope=scan_scope)
    if errors > 0:
        status = "FAIL"
        reason = reason or "errors in output/logs"
    elif warnings > 0 and status == "PASS":
        status = "PASS_WARN"

    duration = round(time.time() - start, 2)
    return {
        "name": name,
        "status": status,
        "duration": duration,
        "stdout": stdout,
        "stderr": stderr,
        "warnings": warnings,
        "errors": errors,
        "reason": reason,
        "log_tail": bot_log_tail,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="mock", choices=["mock", "testnet", "paper", "live"])
    parser.add_argument("--symbol", default="LINKUSDT")
    parser.add_argument("--headless", default="1")
    parser.add_argument("--dry-run", dest="dry_run", default="0")
    parser.add_argument("--use-ws", dest="use_ws", default="0")
    parser.add_argument("--fail-on-warn", dest="fail_on_warn", default="0")
    parser.add_argument("--scan-scope", dest="scan_scope", choices=["stdout", "full", "none"], default="stdout")
    parser.add_argument("--no-log-scan", dest="no_log_scan", action="store_true")
    parser.add_argument("--steps", default="ci_smoke,wallet_locks,sell_grid,smoke_buy_sell_cycle")
    parser.add_argument("--truncate-log", dest="truncate_log", action="store_true")
    args = parser.parse_args(argv)

    # Entorno base
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["ALPHA_ENV"] = args.env
    env["HEADLESS"] = str(args.headless)
    env["DRY_RUN"] = str(args.dry_run)
    env["USE_WS"] = str(args.use_ws)
    env.setdefault("SYMBOL", args.symbol)

    steps = []
    for s in (x.strip() for x in args.steps.split(",") if x.strip()):
        if s == "ci_smoke":
            steps.append(("ci_smoke", [sys.executable, "-m", "scripts.ci_smoke"]))
        elif s == "wallet_locks":
            steps.append(("wallet_locks", [sys.executable, "-m", "pytest", "-q", "tests/test_wallet_locks.py"]))
        elif s == "sell_grid":
            steps.append(("sell_grid", [sys.executable, "-m", "scripts.smoke_sell_grid"]))
        elif s == "smoke_buy_sell_cycle":
            # Ejecutar si existe
            if Path("scripts/smoke_buy_sell_cycle.py").exists():
                steps.append(("smoke_buy_sell_cycle", [sys.executable, "-m", "scripts.smoke_buy_sell_cycle"]))
            else:
                steps.append(("smoke_buy_sell_cycle", None))

    results = []
    # truncar log si se pide
    if args.truncate_log:
        try:
            p = Path("logs/bot.log")
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("w", encoding="utf-8") as _f:
                _f.write("")
        except Exception:
            pass

    for name, argv_list in steps:
        if argv_list is None:
            results.append({
                "name": name, "status": "SKIP", "duration": 0.0, "stdout": "", "stderr": "",
                "warnings": 0, "errors": 0, "reason": "step not present", "log_tail": "",
            })
            continue
        results.append(run_step(name, argv_list, env, scan_scope=args.scan_scope))

    # Reporte
    logs_dir = Path("logs")
    logs_dir.mkdir(parents=True, exist_ok=True)
    report_path = logs_dir / f"autopilot_report_{_ts()}.txt"
    with report_path.open("w", encoding="utf-8") as f:
        f.write(f"Autopilot Report\n")
        f.write(f"Env: env={args.env} headless={args.headless} dry_run={args.dry_run} use_ws={args.use_ws}\n")
        f.write(f"Steps: {args.steps}\n\n")
        total_runs = total_fails = total_warns = total_skips = 0
        for r in results:
            total_runs += 1
            if r["status"] == "FAIL":
                total_fails += 1
            elif r["status"] == "PASS_WARN":
                total_warns += 1
            elif r["status"] == "SKIP":
                total_skips += 1
            f.write(f"{r['name']:<20} {r['status']:<12} {r['duration']:>6.2f}s\n")
            if r.get("reason"):
                f.write(f"  reason: {r['reason']}\n")
            if r.get("warnings") or r.get("errors"):
                f.write(f"  warns={r['warnings']} errors={r['errors']}\n")
        f.write("\n")
        f.write(f"Totals: runs={total_runs} fails={total_fails} warns={total_warns} skips={total_skips}\n")
        # Tail de bot.log
        try:
            bot_log = Path("logs/bot.log")
            if bot_log.exists():
                with bot_log.open("r", encoding="utf-8", errors="ignore") as bf:
                    lines = bf.readlines()
                tail = "".join(lines[-200:])
                f.write("\n--- bot.log (tail) ---\n")
                f.write(tail)
        except Exception:
            pass

    # Imprimir resumen en consola
    for r in results:
        print(f"{r['name']:<20} {r['status']:<12} {r['duration']:>6.2f}s")

    exit_code = 0
    if any(r["status"] == "FAIL" for r in results):
        exit_code = 1
    elif args.fail_on_warn == "1" and any(r["status"] == "PASS_WARN" for r in results):
        exit_code = 2

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())


