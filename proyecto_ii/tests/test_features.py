import pandas as pd

from aml.features import CATEGORICAS, NUMERICAS, crear_features, crear_historial


def test_columnas_de_features(transacciones):
    features = crear_features(transacciones)
    assert list(features.columns) == CATEGORICAS + NUMERICAS
    assert len(features) == len(transacciones)


def test_valores_de_una_transaccion_de_blanqueo(transacciones):
    # la primera fila del fixture es de blanqueo, cambia de moneda y de banco
    primera = crear_features(transacciones).iloc[0]

    assert primera["formato_pago"] == "ACH"
    assert primera["misma_moneda"] == 0
    assert primera["mismo_banco"] == 0
    assert primera["misma_cuenta"] == 0
    assert primera["importe_log"] == 2.0
    assert primera["hora"] == 0


def test_misma_cuenta(transacciones):
    t = transacciones.copy()
    t["cuenta_destino"] = t["cuenta_origen"]
    assert crear_features(t)["misma_cuenta"].eq(1).all()


def test_crear_historial(transacciones):
    t = transacciones.head(4).copy()
    t["cuenta_origen"] = "A0"
    historial = crear_historial(t)

    # la cuenta A0 del banco 010 sale como origen en las 4
    assert historial["transacciones"]["010_A0"] == 4
    # solo la primera de las 4 es blanqueo
    assert historial["blanqueo"]["010_A0"] == 1
    assert "010_B1" not in historial["blanqueo"]


def test_historial_solo_mira_hacia_atras(transacciones):
    t = transacciones.head(4).copy()
    t["cuenta_origen"] = "A0"
    t["es_blanqueo"] = [1, 0, 1, 0]

    features = crear_features(t, con_etiquetas=True)

    assert features["previas_origen"].tolist() == [0, 1, 2, 3]
    # la propia transaccion no cuenta, solo las de antes
    assert features["blanqueo_previo_origen"].tolist() == [0, 1, 1, 2]


def test_sin_etiquetas_no_se_usa_el_blanqueo_del_lote(transacciones):
    t = transacciones.head(4).copy()
    t["cuenta_origen"] = "A0"
    historial = {"transacciones": pd.Series({"010_A0": 10}), "blanqueo": pd.Series({"010_A0": 2})}

    features = crear_features(t, historial)

    assert features["previas_origen"].tolist() == [10, 11, 12, 13]
    assert features["blanqueo_previo_origen"].tolist() == [2, 2, 2, 2]
    assert features["blanqueo_previo_destino"].tolist() == [0, 0, 0, 0]
