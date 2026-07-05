from app.services.rag.generic import is_generic


def test_is_generic_detects_short_content():
    assert is_generic("Alerta", "Corto") is True


def test_is_generic_detects_pattern_in_title():
    assert is_generic("Test notification", "Detailed body with enough characters to pass length.") is True


def test_is_generic_detects_pattern_in_content():
    assert is_generic(
        "Recordatorio",
        "Este es un mensaje genérico con suficiente longitud para pruebas.",
    ) is True


def test_is_generic_rejects_specific_content():
    assert (
        is_generic(
            "Factura #4821 vencida",
            "Su factura #4821 por $1,250 vence el 15/07. Pague en portal empresas.",
        )
        is False
    )
