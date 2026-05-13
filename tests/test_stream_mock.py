import os
import time
import threading


def test_mock_stream_ticks():
    os.environ["ALPHA_ENV"] = "mock"

    from alpha_bot.adapters.stream import start_price_stream, stop_price_stream

    ticks_received = []
    lock = threading.Lock()

    def on_tick(price: float, ts: float) -> None:
        with lock:
            ticks_received.append((price, ts))

    # Iniciar stream
    start_price_stream("LINKUSDT", on_tick)

    # Esperar ~3s para recibir ticks
    time.sleep(3.5)

    # Detener stream
    stop_price_stream()

    # Verificar que se recibieron ticks (al menos 2-3 en 3s con intervalo de 1s)
    with lock:
        assert len(ticks_received) >= 2, f"Esperaba al menos 2 ticks, recibí {len(ticks_received)}"
        # Verificar que los precios son razonables (no cero, no negativos)
        for price, ts in ticks_received:
            assert price > 0, "Precio debe ser positivo"
            assert ts > 0, "Timestamp debe ser positivo"

    print(f"[test_stream_mock] recibí {len(ticks_received)} ticks: OK")




