import os


def test_help_text_contains_sections():
    os.environ["ALPHA_ENV"] = "mock"

    from console_interface import _get_help_text

    text = _get_help_text()
    # Secciones principales
    assert "ÓRDENES DE COMPRA" in text
    assert "VENTAS (WALLET)" in text
    assert "CANCELACIÓN" in text
    assert "UTILIDADES" in text
    assert "DRY RUN" in text
    # Ejemplos concretos
    assert "create_oc 20.00 100" in text
    assert "create_oco_wallet 5.0 2.0 19.00" in text





