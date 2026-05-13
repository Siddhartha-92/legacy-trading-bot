@echo off
set "PYTHONUTF8=1"
set "ALPHA_ENV=testnet"
set "HEADLESS=1"
set "DRY_RUN=1"
set "BINANCE_TESTNET_API_KEY=fake_key_dry_run"
set "BINANCE_TESTNET_API_SECRET=fake_secret_dry_run"
set "BINANCE_TESTNET_BASE_URL=https://testnet.binance.vision/api"
python -m scripts.smoke_testnet_dry_run

