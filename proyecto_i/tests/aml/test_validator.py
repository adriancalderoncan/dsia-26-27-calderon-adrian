import pandas as pd
import pytest

from aml_app.validator import ValidationError, validar_transacciones


def test_todas_validas(transacciones_validas):
    validos, errores = validar_transacciones(transacciones_validas)
    assert len(validos) == 4
    assert len(errores) == 0


def test_la_fecha_se_convierte_a_datetime(transacciones_validas):
    validos, _ = validar_transacciones(transacciones_validas)
    assert validos["fecha"].iloc[0] == pd.Timestamp("2022-09-01 10:00")


@pytest.mark.parametrize("cambio, motivo", [
    ({"cuenta_destino": None}, "valores nulos"),
    ({"importe_pagado": "mucho"}, "valores nulos"),
    ({"fecha": "01-09-2022"}, "fecha con formato incorrecto"),
    ({"importe_pagado": 0, "importe_recibido": 0}, "importe menor o igual que 0"),
    ({"importe_recibido": -1, "moneda_recibida": "Euro"}, "importe menor o igual que 0"),
    ({"moneda_pago": "Peseta"}, "moneda desconocida"),
    ({"formato_pago": "Paypal"}, "formato de pago desconocido"),
    ({"es_blanqueo": 2}, "es_blanqueo distinto de 0 o 1"),
    ({"importe_pagado": 99.0}, "misma moneda con importes distintos"),
])
def test_transaccion_invalida_va_a_errores_con_su_motivo(crear_transaccion, cambio, motivo):
    df = pd.DataFrame([crear_transaccion("800000001"), crear_transaccion("800000002", **cambio)])

    validos, errores = validar_transacciones(df)

    assert len(validos) == 1
    assert len(errores) == 1
    assert errores["motivo"].iloc[0] == motivo


@pytest.mark.parametrize("importe, es_valida", [(0.01, True), (0.000001, True), (0, False), (-5, False)])
def test_bordes_del_importe(crear_transaccion, importe, es_valida):
    df = pd.DataFrame([crear_transaccion(importe_pagado=importe, importe_recibido=importe)])
    validos, _ = validar_transacciones(df)
    assert len(validos) == int(es_valida)


def test_cambio_de_moneda_con_importes_distintos_es_valida(crear_transaccion):
    df = pd.DataFrame([crear_transaccion(moneda_pago="Euro", importe_pagado=90.0)])
    validos, _ = validar_transacciones(df)
    assert len(validos) == 1


def test_transaccion_repetida_se_queda_la_primera(crear_transaccion):
    df = pd.DataFrame([crear_transaccion(), crear_transaccion()])

    validos, errores = validar_transacciones(df)

    assert len(validos) == 1
    assert errores["motivo"].tolist() == ["transaccion repetida"]


def test_no_modifica_el_original(crear_transaccion):
    df = pd.DataFrame([crear_transaccion(importe_pagado="cien")])

    _, errores = validar_transacciones(df)

    assert df.loc[0, "importe_pagado"] == "cien"
    assert errores["motivo"].tolist() == ["valores nulos"]


def test_sin_columnas_obligatorias_lanza_error(transacciones_validas):
    with pytest.raises(ValidationError, match="formato_pago"):
        validar_transacciones(transacciones_validas.drop(columns=["formato_pago"]))
