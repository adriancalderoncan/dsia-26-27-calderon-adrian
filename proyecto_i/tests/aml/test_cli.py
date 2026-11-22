import json
from pathlib import Path

import pandas as pd
import pytest

from aml_app import cli

RUTA_MUESTRA = Path(__file__).resolve().parents[2] / "data" / "transacciones_muestra.csv"


def test_parse_args():
    args = cli.parse_args(["--input", "datos.csv", "--output-dir", "salida"])
    assert args.input == Path("datos.csv")
    assert args.output_dir == Path("salida")


def test_cli_genera_los_tres_ficheros(tmp_path, csv_original):
    # le añado una fila con el formato de pago mal
    original = pd.read_csv(csv_original, dtype=str)
    mala = original.iloc[[0]].copy()
    mala["Payment Format"] = "Paypal"
    entrada = tmp_path / "con_error.csv"
    datos = pd.concat([original, mala])
    datos.columns = [c.replace("Account.1", "Account") for c in datos.columns]
    datos.to_csv(entrada, index=False)
    salida = tmp_path / "out"

    codigo = cli.main(["--input", str(entrada), "--output-dir", str(salida)])

    assert codigo == 0
    metricas = json.loads((salida / "metricas.json").read_text(encoding="utf-8"))
    assert metricas["transacciones_validas"] == 4
    assert metricas["transacciones_invalidas"] == 1
    assert metricas["transacciones_blanqueo"] == 2
    invalidas = pd.read_csv(salida / "transacciones_invalidas.csv")
    assert invalidas["motivo"].tolist() == ["formato de pago desconocido"]


def test_cli_fichero_inexistente_devuelve_2(tmp_path):
    codigo = cli.main(["--input", str(tmp_path / "no_existe.csv"), "--output-dir", str(tmp_path)])
    assert codigo == 2


def test_cli_faltan_columnas_devuelve_2(tmp_path):
    entrada = tmp_path / "malo.csv"
    entrada.write_text("a,b\n1,2\n", encoding="utf-8")
    codigo = cli.main(["--input", str(entrada), "--output-dir", str(tmp_path)])
    assert codigo == 2


@pytest.mark.integration
def test_muestra_real_5000_transacciones(tmp_path):
    codigo = cli.main(["--input", str(RUTA_MUESTRA), "--output-dir", str(tmp_path)])

    metricas = json.loads((tmp_path / "metricas.json").read_text(encoding="utf-8"))
    assert codigo == 0
    assert metricas["transacciones_totales"] == 5000
    assert metricas["transacciones_validas"] == 5000
    assert metricas["transacciones_blanqueo"] == 200
