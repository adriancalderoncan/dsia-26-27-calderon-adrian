"""Entrenamiento del modelo.

Uso (desde la carpeta proyecto_ii)
    python -m aml.train --input ../Datos/ibm_transactions/HI-Small_Trans.csv

Ordena las transacciones por fecha y las parte en 60% entrenamiento, 20% validacion y 20% test,
como recomiendan los autores del dataset. Con validacion se elige el umbral y con test se evalua.

El historial de las cuentas solo usa lo que se sabria en cada momento. Para validar se usa el historial
de entrenamiento y para el test el de entrenamiento y validacion, que es el que se guarda con el modelo.
"""

import argparse
import json
import logging
import time
from pathlib import Path

import pandas as pd

from .datos import DatosError, cargar_transacciones
from .features import crear_features, crear_historial
from .modelo import crear_modelo, elegir_umbral, evaluar, guardar_modelo

logger = logging.getLogger(__name__)

# despues del 10 de septiembre casi todo es blanqueo (lo avisa el autor en kaggle), asi que lo quito
FECHA_FIN = "2022-09-11"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Entrena el modelo de deteccion de blanqueo")
    parser.add_argument("--input", required=True, type=Path, help="csv completo de transacciones")
    parser.add_argument("--modelo", default=Path("modelos/modelo.joblib"), type=Path)
    parser.add_argument("--informe", default=Path("modelos/metricas_modelo.json"), type=Path)
    return parser.parse_args(argv)


def partir_por_fecha(df):
    """Devuelve entrenamiento, validacion y test ordenados por fecha."""
    df = df[df["fecha"] < FECHA_FIN].sort_values("fecha", kind="stable").reset_index(drop=True)
    corte1 = int(len(df) * 0.6)
    corte2 = int(len(df) * 0.8)
    return df.iloc[:corte1], df.iloc[corte1:corte2], df.iloc[corte2:]


def main(argv: list[str] | None = None) -> int:
    """Entrena, elige el umbral, evalua y guarda el modelo y el informe. Devuelve 0 o 2."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)

    try:
        df = cargar_transacciones(args.input)
    except DatosError as e:
        logger.error(e)
        return 2
    if "es_blanqueo" not in df.columns:
        logger.error("Para entrenar hace falta la columna Is Laundering")
        return 2

    entrenamiento, validacion, test = partir_por_fecha(df)
    logger.info("Filas entrenamiento %d, validacion %d, test %d", len(entrenamiento), len(validacion), len(test))

    inicio = time.time()
    modelo = crear_modelo()
    modelo.fit(crear_features(entrenamiento, con_etiquetas=True), entrenamiento["es_blanqueo"])
    segundos = round(time.time() - inicio, 1)
    logger.info("Modelo entrenado en %s segundos", segundos)

    historial_validacion = crear_historial(entrenamiento)
    historial_test = crear_historial(pd.concat([entrenamiento, validacion]))
    prob_validacion = modelo.predict_proba(crear_features(validacion, historial_validacion))[:, 1]
    umbral = elegir_umbral(validacion["es_blanqueo"].to_numpy(), prob_validacion)
    prob_test = modelo.predict_proba(crear_features(test, historial_test))[:, 1]

    informe = {
        "dataset": args.input.name,
        "filas": {"entrenamiento": len(entrenamiento), "validacion": len(validacion), "test": len(test)},
        "segundos_entrenamiento": segundos,
        "umbral": round(umbral, 4),
        "validacion": evaluar(validacion["es_blanqueo"].to_numpy(), prob_validacion, umbral),
        "test": evaluar(test["es_blanqueo"].to_numpy(), prob_test, umbral),
    }
    logger.info("Resultados en test %s", informe["test"])

    guardar_modelo(modelo, umbral, historial_test, args.modelo)
    args.informe.parent.mkdir(parents=True, exist_ok=True)
    args.informe.write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Modelo guardado en %s e informe en %s", args.modelo, args.informe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
