import pytest

from servicio.entrada import a_json, validar_transaccion
from servicio.errores import EntradaInvalida


def test_transaccion_valida(blanqueo):
    df = validar_transaccion(blanqueo)
    assert len(df) == 1
    assert df.loc[0, "fecha"].hour == 10
    assert df.loc[0, "importe_pagado"] == 100.0


def test_bancos_como_numero_no_valen(blanqueo):
    # 70 en vez de "070" no encontraria el historial de la cuenta
    blanqueo["banco_origen"] = 70
    with pytest.raises(EntradaInvalida, match="banco_origen"):
        validar_transaccion(blanqueo)


def test_vuelve_a_json_igual(blanqueo):
    assert a_json(validar_transaccion(blanqueo).iloc[0]) == blanqueo


@pytest.mark.parametrize("datos", [None, [], "hola"])
def test_no_es_un_objeto(datos):
    with pytest.raises(EntradaInvalida):
        validar_transaccion(datos)


def test_faltan_campos(blanqueo):
    del blanqueo["formato_pago"]
    with pytest.raises(EntradaInvalida, match="formato_pago"):
        validar_transaccion(blanqueo)


@pytest.mark.parametrize("campo,valor", [
    ("importe_pagado", 0), ("importe_pagado", -5), ("importe_pagado", "100"), ("importe_pagado", True),
    ("importe_recibido", float("inf")), ("cuenta_origen", ""), ("cuenta_origen", None),
    ("banco_destino", False), ("fecha", "2022-09-01"), ("fecha", 20220901),
])
def test_campos_mal(blanqueo, campo, valor):
    blanqueo[campo] = valor
    with pytest.raises(EntradaInvalida):
        validar_transaccion(blanqueo)
