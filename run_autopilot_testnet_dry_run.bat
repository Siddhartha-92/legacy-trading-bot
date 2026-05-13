@echo off
set "PYTHONUTF8=1"
set "ALPHA_ENV=testnet"
set "HEADLESS=1"
set "DRY_RUN=1"
set "USE_WS=0"
python -m scripts.smoke_autopilot --env testnet --headless 1 --dry-run 1 --use-ws 0 --fail-on-warn 0





