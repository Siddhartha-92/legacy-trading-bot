@echo off
setlocal enableextensions
cd /d "%~dp0"

REM Elegir intérprete en orden: .venv, venv, py -3, python
set "PYTHON_EXE="

if exist ".venv\Scripts\python.exe" (
  set "PYTHON_EXE=.venv\Scripts\python.exe"
  echo [launcher] Usando .venv\Scripts\python.exe
  goto :launch
)

if exist "venv\Scripts\python.exe" (
  set "PYTHON_EXE=venv\Scripts\python.exe"
  echo [launcher] Usando venv\Scripts\python.exe
  goto :launch
)

where py >nul 2>nul
if %errorlevel%==0 (
  for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)"') do set "PYTHON_EXE=%%P"
  if defined PYTHON_EXE (
    echo [launcher] Usando py -3: !PYTHON_EXE!
    goto :launch
  )
)

where python >nul 2>nul
if %errorlevel%==0 (
  for /f "delims=" %%P in ('python -c "import sys; print(sys.executable)"') do set "PYTHON_EXE=%%P"
  if defined PYTHON_EXE (
    echo [launcher] Usando python del PATH: !PYTHON_EXE!
    goto :launch
  )
)

echo [error] No se encontro Python. Instala Python 3.x o crea un venv.
pause
exit /b 1

:launch
set PYTHONUTF8=1
"%PYTHON_EXE%" launch.py
if errorlevel 1 (
  echo.
  echo [fin] Error al ejecutar. Presiona una tecla...
  pause >nul
)
endlocal
