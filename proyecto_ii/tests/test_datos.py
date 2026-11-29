import pandas as pd
import pytest

from aml.datos import DatosError, cargar_transacciones


def test_carga_y_renombra(transacciones):
    assert len(transacciones) == 120
    assert "cuenta_destino" in transacciones.columns
    assert transacciones["banco_origen"].iloc[0] == "010"
    assert transacciones["fecha"].iloc[0] == pd.Timestamp("2022-09-01 00:00")


def test_quita_filas_que_no_se_pueden_usar(tmp_path, csv_transacciones):
    df = pd.read_csv(csv_transacciones, dtype=str)
    df.loc[0, "Amount Paid"] = "0"
    df.loc[1, "Timestamp"] = "ayer"
    df.loc[2, "Payment Format"] = None
    fichero = tmp_path / "con_errores.csv"
    df.to_csv(fichero, index=False)

    assert len(cargar_transacciones(fichero)) == 117


def test_sin_is_laundering_tambien_carga(tmp_path, csv_transacciones):
    df = pd.read_csv(csv_transacciones).drop(columns=["Is Laundering"])
    fichero = tmp_path / "sin_etiqueta.csv"
    df.to_csv(fichero, index=False)

    assert "es_blanqueo" not in cargar_transacciones(fichero).columns


@pytest.mark.parametrize("valor", [None, "si", "2"])
def test_is_laundering_mal(tmp_path, csv_transacciones, valor):
    df = pd.read_csv(csv_transacciones, dtype=str)
    df.loc[0, "Is Laundering"] = valor
    fichero = tmp_path / "etiqueta_mal.csv"
    df.to_csv(fichero, index=False)
    with pytest.raises(DatosError, match="Is Laundering"):
        cargar_transacciones(fichero)


@pytest.mark.parametrize("nombre, contenido, mensaje", [
    ("no_existe.csv", None, "No existe"),
    ("datos.json", "[]", "csv"),
    ("vacio.csv", "", "vacío"),
    ("malo.csv", "a,b\n1,2\n", "Faltan columnas"),
])
def test_errores_de_entrada(tmp_path, nombre, contenido, mensaje):
    fichero = tmp_path / nombre
    if contenido is not None:
        fichero.write_text(contenido, encoding="utf-8")
    with pytest.raises(DatosError, match=mensaje):
        cargar_transacciones(fichero)
