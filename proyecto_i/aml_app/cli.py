"""Punto de entrada de la Parte B.

Uso (desde la carpeta proyecto_i)
    python -m aml_app.cli --input data/transacciones_muestra.csv --output-dir salida/aml
"""

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from .loader import DataLoadError, load
from .metrics import bancos_con_mas_blanqueo, blanqueo_por_formato, blanqueo_por_moneda, pct_cambio_moneda
from .validator import ValidationError, validar_transacciones

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Lee los argumentos de la linea de comandos (argv se usa en los tests)."""
    parser = argparse.ArgumentParser(description="Valida las transacciones de IBM y calcula métricas")
    parser.add_argument("--input", required=True, type=Path, help="csv de transacciones")
    parser.add_argument("--output-dir", required=True, type=Path,
                        help="carpeta donde se guardan las validas, las invalidas y las metricas")
    return parser.parse_args(argv)


def calcular_metricas(validos: pd.DataFrame, errores: pd.DataFrame) -> dict:
    """Junta todas las métricas en un diccionario que se puede guardar como json."""
    return {
        "transacciones_totales": len(validos) + len(errores),
        "transacciones_validas": len(validos),
        "transacciones_invalidas": len(errores),
        "transacciones_blanqueo": int(validos["es_blanqueo"].sum()),
        "blanqueo_por_formato": blanqueo_por_formato(validos).to_dict(orient="index"),
        "blanqueo_por_moneda": blanqueo_por_moneda(validos).to_dict(orient="index"),
        "bancos_con_mas_blanqueo": bancos_con_mas_blanqueo(validos).to_dict(),
        "pct_cambio_moneda": pct_cambio_moneda(validos).to_dict(),
    }


def main(argv: list[str] | None = None) -> int:
    """Carga, valida, calcula las métricas y guarda los resultados.

    Devuelve 0 si todo va bien y 2 si la entrada no se puede usar.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args(argv)

    try:
        transacciones = load(args.input)
        validos, errores = validar_transacciones(transacciones)
    except (DataLoadError, ValidationError) as e:
        logger.error(e)
        return 2

    logger.info("Transacciones validas %d, invalidas %d", len(validos), len(errores))
    if len(errores):
        logger.info("Motivos de descarte\n%s", errores["motivo"].value_counts().to_string())
    logger.info("Blanqueo por formato de pago\n%s", blanqueo_por_formato(validos).to_string())

    metricas = calcular_metricas(validos, errores)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    validos.to_csv(args.output_dir / "transacciones_validas.csv", index=False)
    errores.to_csv(args.output_dir / "transacciones_invalidas.csv", index=False)
    (args.output_dir / "metricas.json").write_text(
        json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info("Resultados guardados en %s", args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
