# TrailBot-Alpha — Refactor roadmap

Objetivo: robustecer el bot existente con arquitectura modular, modo paper, backtesting y CI.

Ramas:
- legacy/initial-drop: foto original del proyecto.
- refactor/bootstrap: rama activa para saneamiento y estructura.

Prioridades inmediatas:
1) Modo **paper** reproducible.
2) Tests de **regresión** para OCO y trailing.
3) Logging estructurado y configuración por entorno.

Estructura objetivo (iterativa):
alpha_bot/
  core/         # señales, riesgo, OCO, trailing
  adapters/     # binance, data feeds
  runtime/      # loops, scheduler
  backtests/    # motor BT común
  cfg/          # settings.toml
  tests/        # pytest
  scripts/      # run_paper.py / run_live.py

---

## 🚀 Inicio rápido

**Usando el launcher con menú:**
Ejecutá `run_launcher.bat` (doble click o desde consola) para elegir backend (MOCK/TESTNET/LIVE) y correr el bot. 
- Siempre usa `.\.venv\Scripts\python.exe` si existe; sino Python del PATH.
- No instala deps automáticamente; si ves error de módulo faltante, instalalo en el venv correcto.

**Diagnóstico:**
```bash
python -m scripts.diagnose_backend
```

**Autopilot de smokes:**
```bash
python -m scripts.smoke_autopilot --scan-scope stdout --truncate-log
```

---

## ⚠️ Problemas comunes

**`ModuleNotFoundError: No module named 'binance'` al elegir TESTNET/LIVE:**
```bash
.\.venv\Scripts\python -m pip install python-binance
```
El launcher usa el Python del venv; asegurate de instalar dependencias ahí.
