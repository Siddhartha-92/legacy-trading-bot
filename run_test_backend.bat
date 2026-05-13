@echo off
REM Test de la API uniforme del backend

echo ============================================================
echo Validacion 1: Import directo de get_klines
echo ============================================================
set ALPHA_ENV=paper
python -c "from alpha_bot.adapters.backend import get_klines; print('OK: get_klines es callable =', callable(get_klines))"
if errorlevel 1 goto error

echo.
echo ============================================================
echo Validacion 2: Test completo de exports
echo ============================================================
python -m tests.test_backend_exports
if errorlevel 1 goto error

echo.
echo ============================================================
echo Validacion 3: Diagnose backend (paper)
echo ============================================================
set ALPHA_ENV=paper
python -m scripts.diagnose_backend
if errorlevel 1 goto error

echo.
echo ============================================================
echo TODAS LAS VALIDACIONES PASARON
echo ============================================================
exit /b 0

:error
echo.
echo ============================================================
echo ERROR: Alguna validacion fallo
echo ============================================================
exit /b 1



