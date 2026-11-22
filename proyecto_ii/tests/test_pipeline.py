import json
from pathlib import Path

import pandas as pd
import pytest

from aml import pipeline

CARPETA = Path(__file__).resolve().parents[1]


def test_parse_args_por_defecto():
    args = pipeline.parse_args(["--input", "datos.csv", "--output-dir", "salida"])
    assert args.proveedor == "mock"
    assert args.explicar == 5
    assert args.modelo == Path("modelos/modelo.joblib")


def test_pipeline_genera_los_ficheros(tmp_path, csv_transacciones, modelo_pequeno):
    salida = tmp_path / "salida"

    codigo = pipeline.main(["--input", str(csv_transacciones), "--output-dir", str(salida),
                            "--modelo", str(modelo_pequeno), "--explicar", "3"])

    assert codigo == 0
    metricas = json.loads((salida / "metricas.json").read_text(encoding="utf-8"))
    assert metricas["transacciones"] == 120
    assert metricas["alertas"] == 30
    assert metricas["evaluacion"]["f1"] == 1.0
    assert metricas["alertas_explicadas"] == 3
    explicaciones = (salida / "explicaciones.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(explicaciones) == 3
    assert json.loads(explicaciones[0])["proveedor"] == "mock"
    assert len(pd.read_csv(salida / "predicciones.csv")) == 120
    assert "Resultados guardados" in (salida / "run.log").read_text(encoding="utf-8")


def test_pipeline_sigue_si_falla_el_llm(tmp_path, csv_transacciones, modelo_pequeno, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    salida = tmp_path / "salida"

    codigo = pipeline.main(["--input", str(csv_transacciones), "--output-dir", str(salida),
                            "--modelo", str(modelo_pequeno), "--proveedor", "hf"])

    assert codigo == 0
    metricas = json.loads((salida / "metricas.json").read_text(encoding="utf-8"))
    assert metricas["alertas_explicadas"] == 0


def test_pipeline_sin_modelo_devuelve_1(tmp_path, csv_transacciones):
    codigo = pipeline.main(["--input", str(csv_transacciones), "--output-dir", str(tmp_path),
                            "--modelo", str(tmp_path / "no_existe.joblib")])
    assert codigo == 1


def test_pipeline_entrada_mala_devuelve_2(tmp_path):
    codigo = pipeline.main(["--input", str(tmp_path / "no_existe.csv"), "--output-dir", str(tmp_path)])
    assert codigo == 2


@pytest.mark.integration
def test_muestra_con_el_modelo_entrenado(tmp_path):
    codigo = pipeline.main(["--input", str(CARPETA / "data" / "muestra.csv"), "--output-dir", str(tmp_path),
                            "--modelo", str(CARPETA / "modelos" / "modelo.joblib")])

    metricas = json.loads((tmp_path / "metricas.json").read_text(encoding="utf-8"))
    assert codigo == 0
    assert metricas["transacciones"] == 5000
    assert metricas["evaluacion"]["blanqueo_real"] == 200
    # tiene que detectar algo de blanqueo y que las alertas no sean todo ruido
    assert metricas["evaluacion"]["blanqueo_detectado"] > 20
    assert metricas["evaluacion"]["precision"] > 0.5
