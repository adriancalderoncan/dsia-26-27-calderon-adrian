import pandas as pd
import pytest

from servicio import PROYECTO_II
from servicio.app import crear_app
from servicio.config import Config

from aml.datos import cargar_transacciones
from aml.features import crear_features, crear_historial
from aml.modelo import crear_modelo, guardar_modelo

CABECERA = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
            "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]

MODELO_REAL = PROYECTO_II / "modelos" / "modelo.joblib"
MUESTRA_REAL = PROYECTO_II / "data" / "muestra.csv"


def fila(i, blanqueo):
    """Igual que en los tests del Proyecto II, las de blanqueo van por ACH y cambian de moneda."""
    if blanqueo:
        return [f"2022/09/01 {i % 24:02d}:00", "010", f"A{i}", "020", f"B{i}", 90.0, "Euro",
                100.0, "US Dollar", "ACH", 1]
    return [f"2022/09/01 {i % 24:02d}:30", "010", f"A{i}", "010", f"B{i}", 50.0, "US Dollar",
            50.0, "US Dollar", "Cheque", 0]


@pytest.fixture
def csv_transacciones(tmp_path):
    filas = [fila(i, i % 4 == 0) for i in range(120)]
    fichero = tmp_path / "transacciones.csv"
    pd.DataFrame(filas, columns=CABECERA).to_csv(fichero, index=False)
    return fichero


@pytest.fixture
def config(tmp_path, csv_transacciones):
    """Modelo pequeño entrenado con las 120 transacciones y todo en tmp_path."""
    transacciones = cargar_transacciones(csv_transacciones)
    modelo = crear_modelo(min_hoja=5)
    modelo.fit(crear_features(transacciones, con_etiquetas=True), transacciones["es_blanqueo"])
    ruta = tmp_path / "modelo.joblib"
    guardar_modelo(modelo, 0.5, crear_historial(transacciones), ruta)
    return Config(proveedor="mock", modelo_path=ruta, metricas_modelo_path=tmp_path / "no_hay.json",
                  muestra_path=csv_transacciones, etiquetas_path=tmp_path / "salida" / "etiquetas.jsonl",
                  timeout_ia=0.2, log_level="INFO")


@pytest.fixture
def client(config, monkeypatch):
    monkeypatch.delenv("MOCK_FALLO", raising=False)
    return crear_app(config).test_client()


@pytest.fixture
def blanqueo():
    """Una transacción que el modelo pequeño marca como alerta."""
    return {"fecha": "2022/09/02 10:00", "banco_origen": "010", "cuenta_origen": "X1",
            "banco_destino": "020", "cuenta_destino": "Y1", "importe_recibido": 90.0,
            "moneda_recibida": "Euro", "importe_pagado": 100.0, "moneda_pago": "US Dollar",
            "formato_pago": "ACH"}


@pytest.fixture
def normal():
    return {"fecha": "2022/09/02 10:30", "banco_origen": "010", "cuenta_origen": "X2",
            "banco_destino": "010", "cuenta_destino": "Y2", "importe_recibido": 50.0,
            "moneda_recibida": "US Dollar", "importe_pagado": 50.0, "moneda_pago": "US Dollar",
            "formato_pago": "Cheque"}
