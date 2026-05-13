# Quickstart — Legacy Trailing Bot

![CI Status](https://github.com/TU_USUARIO/TU_REPO/actions/workflows/ci.yml/badge.svg)

> **Nota**: para habilitar el badge, reemplazá `TU_USUARIO/TU_REPO` con tu usuario y repo de GitHub.

## Requisitos

- **Python 3.13** (o compatible).
- **venv** (recomendado).
- **Dependencias**:
  ```bash
  pip install -r requirements.txt
  ```
  (o instalar manualmente: `python-binance`, `python-dotenv`, `pytest`).

---

## Setup credenciales (testnet)

1. Crear cuenta en [Binance Testnet](https://testnet.binance.vision/).
2. Generar API Key/Secret.
3. Crear archivo `Keys_testnet.env` en la raíz:
   ```env
   ALPHA_ENV=testnet
   ALPHA_ENV_MARKER=TESTNET_OK_V1
   BINANCE_TESTNET_API_KEY=tu_api_key_aqui
   BINANCE_TESTNET_API_SECRET=tu_api_secret_aqui
   BINANCE_TESTNET_BASE_URL=https://testnet.binance.vision/api
   BINANCE_TESTNET_SIG_ALGO=hmac
   SYMBOL=LINKUSDT
   ```

---

## Modo mock (sin API)

**Uso**: testing rápido sin credenciales.

```bat
run_mock_headless_once.bat
```

o manualmente:
```bash
set ALPHA_ENV=mock
python main.py
```

- Simula fills inmediatos si precio mercado <= límite buy.
- Puedes cambiar precio con `paper_set_price <price>` en consola.

---

## Modo dry-run (testnet sin enviar órdenes)

**Uso**: probar lógica con datos reales pero sin gastar balance.

```bat
run_testnet_dry_run.bat
```

o manualmente:
```bash
set ALPHA_ENV=testnet
set DRY_RUN=1
python main.py
```

- Lee precios/velas/cuenta desde testnet.
- Simula envío/cancelación de órdenes (loguea pero no manda a API).

---

## Modo testnet normal

**Uso**: trading real en testnet con fondos de prueba.

```bat
run_testnet.bat
```

o manualmente:
```bash
set ALPHA_ENV=testnet
set DOTENV_PATH=Keys_testnet.env
python main.py
```

- Envía órdenes reales a testnet.
- Requiere credenciales válidas en `Keys_testnet.env`.

---

## Comandos de consola

Al iniciar sin `HEADLESS=1`, se abre la consola interactiva. Escribí `help` para ver la lista completa.

### Ejemplos rápidos

**Comprar** (orden límite):
```
create_oc 20.00 100
```
(compra LINK a 20.00 USDT por 100 USDT).

**Comprar + OCO automática al fill**:
```
create_oc_oco 20.00 100 2.0 19.00
```
(compra a 20.00; al llenar, crea trailing 2% con SL fijo 19.00).

**OCO sobre wallet** (vender LINK que ya tenés):
```
create_oco_wallet 5.0 2.0 19.00
```
(vende 5 LINK con trailing 2% y SL 19.00).

**Cancelar OC/OCO**:
```
cancel_oc <internal_id>
cancel_oco <internal_id>
```

**Ver estado**:
```
status
```
(o alias `s`).

**Salir**:
```
exit
```

---

## Testing local

### Smoke e2e (mock)
```bash
python -m scripts.smoke_mock
```

### Smoke de comandos
```bash
python -m scripts.smoke_commands_mock
```

### CI completo
```bat
run_ci_smoke.bat
```
(corre todos los smokes + tests de precisión; exit code != 0 si falla).

### Suite pytest
```bash
python -m pytest -q
```

---

## Troubleshooting

### Error `-2014` o `-2015` (API keys inválidas)

**Causa**: credenciales incorrectas o marker inválido.

**Solución**:
1. Verificar `Keys_{env}.env` tiene las claves correctas.
2. Verificar `ALPHA_ENV_MARKER` coincide (ej: `TESTNET_OK_V1` para testnet).
3. Si usás `DOTENV_PATH`, asegurate que apunte al archivo correcto.

**Comportamiento del bot**: deshabilita sync de órdenes/wallet y sigue corriendo (no loop infinito).

---

### Error `-1111` (quantity has too much precision)

**Causa**: qty o price con demasiados decimales.

**Solución**: los formatters en `alpha_bot/adapters/formatters.py` ya se aplican automáticamente en `order_manager`. Si aún falla:
1. Revisar filtros del símbolo: `get_symbol_filters(symbol)`.
2. Verificar que `tickSize` y `stepSize` sean correctos.

---

### Lock de estado (timeout al guardar)

**Causa**: otra instancia del bot tiene el lock de `binance_state.json.lock`.

**Solución**:
1. Cerrar la otra instancia.
2. Si quedó zombie, borrar `.lock` manualmente:
   ```bash
   del binance_state.json.lock
   ```
3. El bot limpia locks antiguos (>10min) al arrancar automáticamente.

---

### Bot no termina (headless)

**Causa**: algún hilo no daemon o loop infinito sin sleep.

**Solución**:
1. Todos los hilos en `main.py` son `daemon=True`.
2. `sys.exit(0)` o `KeyboardInterrupt` debería terminarlos.
3. Si aún cuelga, revisar loops personalizados en módulos custom.

---

### Órdenes no reconcilian al reiniciar

**Causa**: reconciliación falla por errores de API o símbolo incorrecto.

**Solución**:
1. Revisar logs al inicio: `Reconciliando órdenes abiertas para {symbol}...`.
2. Si falla, corregir credenciales o símbolo en `config.json`.

---

## Resumen de flujo típico

1. **Setup**:
   ```bash
   pip install -r requirements.txt
   # Crear Keys_testnet.env con tus credenciales
   ```

2. **Prueba rápida (mock)**:
   ```bat
   run_ci_smoke.bat
   ```

3. **Testnet dry-run**:
   ```bat
   run_testnet_dry_run.bat
   ```

4. **Testnet real**:
   ```bat
   run_testnet.bat
   ```
   (consola interactiva: `create_oc 20.00 100`, `status`, `exit`).

5. **Producción (live)**:
   - Verificar TRES veces que `Keys_live.env` tiene `LIVE_OK_V1`.
   - Ejecutar:
     ```bash
     set DOTENV_PATH=Keys_live.env
     python main.py
     ```

---

## Archivo de estado

- **Archivo**: `binance_state.json` (default).
- **Contiene**: órdenes, trailing_stops, wallet, pending, order_id_counter.
- **Persistencia**: automática (cada operación + atexit + shutdown handler).
- **Backup**: recomendado hacer copias periódicas en live.

---

## Logging

- **Formato**: `%(levelname)s: %(message)s`.
- **Nivel**: configurar con `set LOG_LEVEL=DEBUG`.
- **Logger**: todos los módulos usan `alpha_bot.logging_setup.get_logger(__name__)`.
- **Idioma**: español por defecto (mensajes de cara al usuario).
- **Archivo**: logs rotativos en `logs/bot.log` (máx 2 MB, 5 backups).

---

## Guardas de seguridad (TESTNET/LIVE)

Para evitar errores costosos, podés configurar límites antes de operar:

### Variables de seguridad

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `MAX_ORDER_NOTIONAL_USDT` | Notional máximo por orden (USDT) | `500.0` |
| `MAX_DAILY_NOTIONAL_USDT` | Notional máximo acumulado en el día (USDT) | `2000.0` |
| `SYMBOL_WHITELIST` | Símbolos permitidos (separados por coma) | `LINKUSDT,BTCUSDT` |

### Uso

En `Keys_testnet.env` o `Keys_live.env`:
```env
MAX_ORDER_NOTIONAL_USDT=500.0
MAX_DAILY_NOTIONAL_USDT=2000.0
SYMBOL_WHITELIST=LINKUSDT
```

Si una orden supera estos límites, el bot lanza `RuntimeError` y **no envía la orden**.

### Seguimiento diario

- El bot resetea el contador de notional diario a las 00:00 UTC.
- El acumulado se persiste en `state_manager` (no en el .env).

---

## GitHub Actions (CI)

El repo incluye un workflow de CI que corre automáticamente los smokes con backend mock.

### Activación

1. Subir el código a GitHub (push).
2. Los tests corren en cada push/PR contra las ramas configuradas.
3. Ver resultados en la pestaña "Actions" del repo.

### Configuración

Archivo: `.github/workflows/ci.yml`

- **Plataformas**: Ubuntu y Windows.
- **Python**: 3.13.
- **Backend**: mock (sin credenciales).
- **Tests**: `python -m scripts.ci_smoke`.

Si los tests fallan, los logs se suben como artifacts (disponibles por 7 días).

### Badge en README

Reemplazá `TU_USUARIO/TU_REPO` en el badge al inicio de este archivo con tu usuario/repo de GitHub.

---

## Próximos pasos

- [ ] Agregar soporte para órdenes SELL/SHORT (sólo BUY por ahora).
- [ ] Websockets nativos Binance (actualmente fallback a REST).
- [ ] Dashboard web (opcional).
- [ ] Estrategias pre-programadas (grid, DCA, etc).

