import json

import joblib
import numpy as np
import pytest

from aml import train
from aml.features import crear_features
from aml.modelo import ModeloError, cargar_modelo, crear_modelo, elegir_umbral, evaluar, predecir


def test_cargar_y_predecir(modelo_pequeno, transacciones):
    guardado = cargar_modelo(modelo_pequeno)

    resultado = predecir(guardado, crear_features(transacciones))

    assert list(resultado.columns) == ["probabilidad", "alerta"]
    assert resultado["probabilidad"].between(0, 1).all()
    # el patron del fixture es muy facil asi que tiene que acertar todas
    assert resultado["alerta"].tolist() == transacciones["es_blanqueo"].tolist()


def test_cargar_modelo_que_no_existe(tmp_path):
    with pytest.raises(ModeloError, match="No existe"):
        cargar_modelo(tmp_path / "no_existe.joblib")


def test_cargar_fichero_que_no_es_un_modelo(tmp_path):
    ruta = tmp_path / "otra_cosa.joblib"
    joblib.dump([1, 2, 3], ruta)
    with pytest.raises(ModeloError, match="valido"):
        cargar_modelo(ruta)


def test_elegir_umbral_separa_bien():
    y = np.array([0, 0, 1, 1])
    probabilidades = np.array([0.1, 0.2, 0.7, 0.9])
    assert elegir_umbral(y, probabilidades) == 0.7


def test_evaluar_con_resultado_conocido():
    y = np.array([0, 0, 1, 1])
    probabilidades = np.array([0.1, 0.8, 0.9, 0.2])

    metricas = evaluar(y, probabilidades, 0.5)

    assert metricas["precision"] == 0.5
    assert metricas["recall"] == 0.5
    assert metricas["f1"] == 0.5
    assert metricas["alertas"] == 2
    assert metricas["blanqueo_detectado"] == 1


def test_partir_por_fecha_quita_lo_de_despues_del_10(transacciones):
    t = transacciones.copy()
    t.loc[0, "fecha"] = t.loc[0, "fecha"].replace(day=15)

    entrenamiento, validacion, test = train.partir_por_fecha(t)

    assert len(entrenamiento) + len(validacion) + len(test) == 119
    assert len(entrenamiento) == 71
    assert entrenamiento["fecha"].is_monotonic_increasing


def test_train_guarda_modelo_e_informe(tmp_path, csv_transacciones, monkeypatch):
    # con 120 filas no se puede usar el minimo de 200 por hoja del modelo de verdad
    monkeypatch.setattr(train, "crear_modelo", lambda: crear_modelo(min_hoja=5))
    modelo = tmp_path / "modelo.joblib"
    informe = tmp_path / "informe.json"

    codigo = train.main(["--input", str(csv_transacciones), "--modelo", str(modelo), "--informe", str(informe)])

    assert codigo == 0
    assert cargar_modelo(modelo)["umbral"] > 0
    datos = json.loads(informe.read_text(encoding="utf-8"))
    assert datos["filas"] == {"entrenamiento": 72, "validacion": 24, "test": 24}
    assert datos["test"]["f1"] == 1.0


def test_train_con_fichero_que_no_existe(tmp_path):
    assert train.main(["--input", str(tmp_path / "no_existe.csv")]) == 2
