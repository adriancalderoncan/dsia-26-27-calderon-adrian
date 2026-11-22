from aml_app.metrics import bancos_con_mas_blanqueo, blanqueo_por_formato, blanqueo_por_moneda, pct_cambio_moneda


def test_blanqueo_por_formato(transacciones_validas):
    resultado = blanqueo_por_formato(transacciones_validas)

    # Cheque tiene 1 de 1, ACH 1 de 2 y Wire 0 de 1
    assert list(resultado.index) == ["Cheque", "ACH", "Wire"]
    assert resultado.loc["ACH", "transacciones"] == 2
    assert resultado.loc["ACH", "blanqueo"] == 1
    assert resultado.loc["ACH", "pct_blanqueo"] == 50.0


def test_blanqueo_por_moneda(transacciones_validas):
    resultado = blanqueo_por_moneda(transacciones_validas)

    assert resultado.loc["Euro", "pct_blanqueo"] == 100.0
    assert resultado.loc["US Dollar", "pct_blanqueo"] == round(1 / 3 * 100, 2)


def test_bancos_con_mas_blanqueo(transacciones_validas):
    resultado = bancos_con_mas_blanqueo(transacciones_validas)
    assert resultado.to_dict() == {"010": 1, "030": 1}


def test_pct_cambio_moneda(transacciones_validas):
    resultado = pct_cambio_moneda(transacciones_validas)
    assert resultado.to_dict() == {"blanqueo": 50.0, "normal": 0.0}
