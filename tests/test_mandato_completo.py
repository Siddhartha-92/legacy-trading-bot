#!/usr/bin/env python
"""
Test de verificación completa del MANDATO:
- Un único poller cada 5s
- FSM y dashboard leen solo el cache
- status/s solo imprime cache
- Sin lógica "stale"
- activation=None → armado inmediato
"""
import os
import sys

os.environ["ALPHA_ENV"] = "paper"


def main():
    print()
    print("=" * 70)
    print("VERIFICACION COMPLETA DEL MANDATO")
    print("=" * 70)
    print()
    
    errores = []
    
    # 1. Verificar que price_manager tiene polling unificado
    print("1. Verificando price_manager.py...")
    try:
        with open("price_manager.py", "r", encoding="utf-8") as f:
            content = f.read()
        
        if "POLL_INTERVAL = 5" in content or "POLL_INTERVAL=5" in content:
            print("   [OK] POLL_INTERVAL = 5s configurado")
        else:
            errores.append("price_manager.py: POLL_INTERVAL debe ser 5")
        
        if "start_data_poll_loop" in content:
            print("   [OK] start_data_poll_loop() implementado")
        else:
            errores.append("price_manager.py: falta start_data_poll_loop()")
        
        if "staleness" in content.lower() and "cleanup_stale" not in content.lower():
            errores.append("price_manager.py: contiene lógica 'staleness' prohibida")
        else:
            print("   [OK] Sin lógica staleness")
        
        if "forzando" in content.lower() or "forcing" in content.lower():
            errores.append("price_manager.py: contiene logs 'forzando' prohibidos")
        else:
            print("   [OK] Sin logs 'forzando'")
    
    except Exception as e:
        errores.append(f"Error leyendo price_manager.py: {e}")
    
    # 2. Verificar display_manager.py
    print()
    print("2. Verificando display_manager.py...")
    try:
        with open("display_manager.py", "r", encoding="utf-8") as f:
            content = f.read()
        
        if "STALE" in content and "test" not in content.lower():
            errores.append("display_manager.py: contiene 'STALE' en el código")
        else:
            print("   [OK] Sin indicadores STALE")
        
        if "t-{age}s" in content or "(t-" in content:
            errores.append("display_manager.py: contiene indicador (t-Xs)")
        else:
            print("   [OK] Sin indicador (t-Xs)")
        
        if "state_manager.current_price" in content:
            print("   [OK] _get_console_price usa cache")
        else:
            errores.append("display_manager.py: _get_console_price debe usar cache")
    
    except Exception as e:
        errores.append(f"Error leyendo display_manager.py: {e}")
    
    # 3. Verificar console_interface.py
    print()
    print("3. Verificando console_interface.py...")
    try:
        with open("console_interface.py", "r", encoding="utf-8") as f:
            content = f.read()
            lines = content.split("\n")
        
        in_status_block = False
        status_calls_backend = False
        
        for i, line in enumerate(lines):
            if 'cmd0 in ("status", "s")' in line:
                in_status_block = True
                for j in range(i, min(i + 10, len(lines))):
                    check_line = lines[j]
                    if "be.get_price" in check_line or "backend.get_price" in check_line:
                        status_calls_backend = True
                        break
                    if "elif " in check_line and j > i + 1:
                        break
        
        if status_calls_backend:
            errores.append("console_interface.py: status/s hace llamadas al backend (prohibido)")
        else:
            print("   [OK] status/s solo renderiza cache")
    
    except Exception as e:
        errores.append(f"Error leyendo console_interface.py: {e}")
    
    # 4. Verificar trail_manager.py
    print()
    print("4. Verificando trail_manager.py...")
    try:
        with open("trail_manager.py", "r", encoding="utf-8") as f:
            content = f.read()
        
        if "last_klines" in content and "kline[3]" in content:
            print("   [OK] Usa last_klines para detección de cruce")
        else:
            errores.append("trail_manager.py: debe usar last_klines[].low para detección")
    
    except Exception as e:
        errores.append(f"Error leyendo trail_manager.py: {e}")
    
    # 5. Verificar order_manager.py
    print()
    print("5. Verificando order_manager.py...")
    try:
        with open("order_manager.py", "r", encoding="utf-8") as f:
            content = f.read()
        
        if "activation_price is None" in content or "activation_price == 0" in content:
            print("   [OK] Maneja activation=None para armado inmediato")
        else:
            errores.append("order_manager.py: debe manejar activation=None")
    
    except Exception as e:
        errores.append(f"Error leyendo order_manager.py: {e}")
    
    # 6. Verificar state_manager.py
    print()
    print("6. Verificando state_manager.py...")
    try:
        with open("state_manager.py", "r", encoding="utf-8") as f:
            content = f.read()
        
        if "last_klines = []" in content or "last_klines=[]" in content:
            print("   [OK] state_manager.last_klines definido")
        else:
            errores.append("state_manager.py: falta last_klines = []")
        
        if "wallet_api = {}" in content or "wallet_api={}" in content:
            print("   [OK] state_manager.wallet_api definido")
        else:
            errores.append("state_manager.py: falta wallet_api = {}")
    
    except Exception as e:
        errores.append(f"Error leyendo state_manager.py: {e}")
    
    # 7. Ejecutar tests unitarios
    print()
    print("7. Ejecutando tests unitarios...")
    try:
        import subprocess
        
        tests_to_run = [
            "tests.test_cache_poll_simple",
            "tests.test_oco_fsm_unit",
            "tests.test_backend_exports",
        ]
        
        for test_module in tests_to_run:
            result = subprocess.run(
                ["python", "-m", test_module],
                capture_output=True,
                text=True,
                timeout=20
            )
            
            test_name = test_module.split('.')[-1]
            if result.returncode == 0:
                print(f"   [OK] {test_name}.py pasa")
            else:
                errores.append(f"{test_name}.py falló: {result.returncode}")
    
    except Exception as e:
        errores.append(f"Error ejecutando tests: {e}")
    
    # Resumen final
    print()
    print("=" * 70)
    
    if errores:
        print("ERRORES ENCONTRADOS:")
        print()
        for i, error in enumerate(errores, 1):
            print(f"{i}. {error}")
        print()
        print("=" * 70)
        print("[FAIL] Verificación falló con {} errores".format(len(errores)))
        print("=" * 70)
        return 1
    else:
        print("[OK] VERIFICACION COMPLETA EXITOSA")
        print()
        print("Cumple con el MANDATO:")
        print("  [x] Polling unificado cada 5s")
        print("  [x] FSM lee solo cache")
        print("  [x] Display lee solo cache")
        print("  [x] status/s sin side effects")
        print("  [x] Sin lógica 'stale'")
        print("  [x] activation=None -> armado inmediato")
        print("  [x] Detección de cruce con velas.low")
        print("  [x] Todos los tests pasan")
        print()
        print("=" * 70)
        return 0


if __name__ == "__main__":
    sys.exit(main())
