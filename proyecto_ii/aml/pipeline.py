"""Pipeline completo, carga las transacciones, predice con el modelo y explica las alertas.

Uso (desde la carpeta proyecto_ii)
    python -m aml.pipeline --input data/muestra.csv --output-dir salida
    python -m aml.pipeline --input data/muestra.csv --output-dir salida --proveedor hf --explicar 3

Deja en --output-dir
    predicciones.csv     las transacciones con la probabilidad y la alerta
    metricas.json        cuantas alertas hay y, si el csv trae Is Laundering, precision, recall y F1
    explicaciones.jsonl  una linea por alerta explicada por el LLM
    run.log              el log de la ejecucion

Codigos de salida
    0 todo bien
    1 no se puede cargar el modelo
    2 la entrada esta mal (no existe el fichero o faltan columnas)
"""

import argparse
import json
import logging
import time
from dataclasses import asdict
from pathlib import Path

from .datos import DatosError, cargar_transacciones
from .features import crear_features
from .hf_client import HFClientError, crear_prompt, explicar_con_reintentos
from .modelo import ModeloError, cargar_modelo, evaluar, predecir

logger = logging.getLogger("aml")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Detecta transacciones sospechosas de blanqueo")
    parser.add_argument("--input", required=True, type=Path, help="csv de transacciones")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--modelo", default=Path("modelos/modelo.joblib"), type=Path)
    parser.add_argument("--proveedor", default="mock", choices=["mock", "hf"])
    parser.add_argument("--modelo-hf", default=None, help="id del modelo del Hub (owner/name)")
    parser.add_argument("--explicar", default=5, type=int, help="cuantas alertas se mandan al LLM")
    return parser.parse_args(argv)


def preparar_log(output_dir: Path) -> None:
    """Log por consola y tambien en run.log (se sobrescribe en cada ejecucion)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    for handler in [logging.StreamHandler(), logging.FileHandler(output_dir / "run.log", mode="w", encoding="utf-8")]:
        handler.setFormatter(formato)
        logger.addHandler(handler)


def explicar_alertas(resultado, n, proveedor, modelo_hf) -> list[dict]:
    """Manda al LLM las n alertas con mas probabilidad. Si falla sigue sin explicaciones."""
    alertas = resultado[resultado["alerta"] == 1].sort_values("probabilidad", ascending=False).head(n)
    explicaciones = []
    for indice, fila in alertas.iterrows():
        inicio = time.time()
        try:
            respuesta = explicar_con_reintentos(proveedor, crear_prompt(fila, fila["probabilidad"]), modelo_hf)
        except HFClientError as e:
            logger.error("No se han podido explicar las alertas, %s", e)
            break
        latencia_ms = round((time.time() - inicio) * 1000)
        logger.info("Alerta %d explicada con %s en %d ms", indice, respuesta.proveedor, latencia_ms)
        explicaciones.append({"fila": int(indice), "probabilidad": float(fila["probabilidad"]),
                              "latencia_ms": latencia_ms, **asdict(respuesta)})
    return explicaciones


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preparar_log(args.output_dir)
    logger.info("Empieza el pipeline con %s", args.input)

    try:
        transacciones = cargar_transacciones(args.input)
    except DatosError as e:
        logger.error(e)
        return 2
    try:
        guardado = cargar_modelo(args.modelo)
    except ModeloError as e:
        logger.error(e)
        return 1

    features = crear_features(transacciones, guardado["historial"])
    prediccion = predecir(guardado, features)
    # el blanqueo previo de las cuentas tambien se guarda porque ayuda a explicar la alerta
    previo = features[["blanqueo_previo_origen", "blanqueo_previo_destino"]]
    resultado = transacciones.join(previo).join(prediccion)
    logger.info("Transacciones %d, alertas %d", len(resultado), resultado["alerta"].sum())

    metricas = {"transacciones": len(resultado), "alertas": int(resultado["alerta"].sum()),
                "umbral": guardado["umbral"]}
    if "es_blanqueo" in resultado.columns:
        metricas["evaluacion"] = evaluar(resultado["es_blanqueo"].to_numpy(),
                                         resultado["probabilidad"].to_numpy(), guardado["umbral"])
        logger.info("Evaluacion con la etiqueta real %s", metricas["evaluacion"])

    explicaciones = explicar_alertas(resultado, args.explicar, args.proveedor, args.modelo_hf)
    metricas["alertas_explicadas"] = len(explicaciones)

    resultado.to_csv(args.output_dir / "predicciones.csv", index=False)
    (args.output_dir / "metricas.json").write_text(
        json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    with open(args.output_dir / "explicaciones.jsonl", "w", encoding="utf-8") as f:
        for linea in explicaciones:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")

    logger.info("Resultados guardados en %s", args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
