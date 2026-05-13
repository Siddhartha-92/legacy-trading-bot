@echo off
setlocal
set DOTENV_PATH=%CD%\Keys_testnet.env
set ALPHA_ENV=testnet
set ALPHA_ENV_MARKER=TESTNET_OK_V1
set HEADLESS=1
python main.py
endlocal




