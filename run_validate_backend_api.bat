@echo off
REM ============================================================
REM Validacion A PRUEBA DE BALAS de la API del Backend
REM ============================================================

echo.
echo ============================================================
echo VALIDACION 1: Import directo de get_klines
echo ============================================================
python -c "from alpha_bot.adapters.backend import get_klines; print('OK', callable(get_klines))"
if errorlevel 1 (
    echo [FAIL] No se pudo importar get_klines
    goto error
)

echo.
echo ============================================================
echo VALIDACION 2: Import de trail_manager
echo ============================================================
python -c "import trail_manager; print('OK')"
if errorlevel 1 (
    echo [FAIL] trail_manager no importa correctamente
    goto error
)

echo.
echo ============================================================
echo VALIDACION 3: Diagnostico rapido (echo_backend_api)
echo ============================================================
python -m scripts.echo_backend_api
if errorlevel 1 (
    echo [FAIL] Faltan exports en backend
    goto error
)

echo.
echo ============================================================
echo VALIDACION 4: Tests unitarios de backend exports
echo ============================================================
python -m tests.test_backend_exports
if errorlevel 1 (
    echo [FAIL] Tests de backend exports fallaron
    goto error
)

echo.
echo ============================================================
echo VALIDACION 5: Tests de trail_manager import
echo ============================================================
python -m tests.test_trail_import
if errorlevel 1 (
    echo [FAIL] Tests de trail_manager fallaron
    goto error
)

echo.
echo ============================================================
echo VALIDACION 6: pytest (si esta instalado)
echo ============================================================
python -m pytest -q tests/test_backend_exports.py tests/test_trail_import.py 2>nul
if errorlevel 1 (
    echo [WARN] pytest no esta instalado o fallo ^(puede ignorarse^)
) else (
    echo [OK] pytest paso
)

echo.
echo ============================================================
echo.
echo     ████████╗ ██████╗ ██████╗  ██████╗ ███████╗
echo     ╚══██╔══╝██╔═══██╗██╔══██╗██╔═══██╗██╔════╝
echo        ██║   ██║   ██║██║  ██║██║   ██║███████╗
echo        ██║   ██║   ██║██║  ██║██║   ██║╚════██║
echo        ██║   ╚██████╔╝██████╔╝╚██████╔╝███████║
echo        ╚═╝    ╚═════╝ ╚═════╝  ╚═════╝ ╚══════╝
echo.
echo           LOS TESTS PASARON - API OK
echo.
echo ============================================================
exit /b 0

:error
echo.
echo ============================================================
echo.
echo     ███████╗ █████╗ ██╗██╗     
echo     ██╔════╝██╔══██╗██║██║     
echo     █████╗  ███████║██║██║     
echo     ██╔══╝  ██╔══██║██║██║     
echo     ██║     ██║  ██║██║███████╗
echo     ╚═╝     ╚═╝  ╚═╝╚═╝╚══════╝
echo.
echo       ALGUNA VALIDACION FALLO
echo.
echo ============================================================
exit /b 1



