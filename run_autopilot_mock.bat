@echo off
set "PYTHONUTF8=1"
set "ALPHA_ENV=mock"
set "HEADLESS=1"
set "DRY_RUN=0"
set "USE_WS=0"
python -m scripts.smoke_autopilot --env mock --headless 1 --dry-run 0 --use-ws 0 --fail-on-warn 0





