import pandas as pd
import pytest

from aml.datos import cargar_transacciones
from aml.features import crear_features, crear_historial
from aml.modelo import crear_modelo, guardar_modelo

CABECERA = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
            "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]


def fila(i, blanqueo):
    """Una transaccion con la forma del csv de IBM. Las de blanqueo van por ACH y cambian de moneda."""
    if blanqueo:
        return [f"2022/09/01 {i % 24:02d}:00", "010", f"A{i}", "020", f"B{i}", 90.0, "Euro",
                100.0, "US Dollar", "ACH", 1]
    return [f"2022/09/01 {i % 24:02d}:30", "010", f"A{i}", "010", f"B{i}", 50.0, "US Dollar",
            50.0, "US Dollar", "Cheque", 0]


@pytest.fixture
def csv_transacciones(tmp_path):
    """120 transacciones, una de cada 4 es blanqueo. Asi hay blanqueo en todos los trozos del split."""
    filas = [fila(i, i % 4 == 0) for i in range(120)]
    fichero = tmp_path / "transacciones.csv"
    pd.DataFrame(filas, columns=CABECERA).to_csv(fichero, index=False)
    return fichero


@pytest.fixture
def transacciones(csv_transacciones):
    return cargar_transacciones(csv_transacciones)


@pytest.fixture
def modelo_pequeno(tmp_path, transacciones):
    """Un modelo entrenado con las 120 transacciones y guardado con joblib."""
    modelo = crear_modelo(min_hoja=5)
    modelo.fit(crear_features(transacciones, con_etiquetas=True), transacciones["es_blanqueo"])
    ruta = tmp_path / "modelo.joblib"
    guardar_modelo(modelo, 0.5, crear_historial(transacciones), ruta)
    return ruta
