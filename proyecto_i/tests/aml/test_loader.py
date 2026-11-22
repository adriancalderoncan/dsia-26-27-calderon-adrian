import pytest

from aml_app.loader import COLUMNAS, DataLoadError, load


def test_load_renombra_las_columnas(csv_original):
    df = load(csv_original)

    assert len(df) == 4
    assert list(df.columns) == list(COLUMNAS.values())


def test_load_mantiene_los_ceros_del_banco(csv_original):
    df = load(csv_original)
    assert df["banco_origen"].iloc[0] == "010"


def test_load_path_inexistente_lanza_dataloaderror(tmp_path):
    with pytest.raises(DataLoadError, match="No existe"):
        load(tmp_path / "no_existe.csv")


def test_load_extension_no_csv_lanza_dataloaderror(tmp_path):
    fichero = tmp_path / "transacciones.json"
    fichero.write_text("[]", encoding="utf-8")
    with pytest.raises(DataLoadError, match="csv"):
        load(fichero)


def test_load_fichero_vacio_lanza_dataloaderror(tmp_path):
    fichero = tmp_path / "vacio.csv"
    fichero.write_text("", encoding="utf-8")
    with pytest.raises(DataLoadError, match="vacío"):
        load(fichero)
