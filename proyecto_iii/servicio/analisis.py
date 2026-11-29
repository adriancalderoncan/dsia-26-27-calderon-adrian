"""Predicción con el modelo del Proyecto II y actualización del historial de las cuentas.

No sabe nada de HTTP, recibe DataFrames y devuelve DataFrames o diccionarios.
"""

import json
import logging
from pathlib import Path

import pandas as pd
from aml.features import crear_features, cuentas
from aml.modelo import evaluar, predecir

from .entrada import a_json, clave, validar_transaccion
from .errores import EntradaInvalida

logger = logging.getLogger("servicio.analisis")


def analizar(guardado: dict, transacciones: pd.DataFrame) -> pd.DataFrame:
    """Lo mismo que hace aml.pipeline, features con el historial, probabilidad y alerta."""
    features = crear_features(transacciones, guardado["historial"])
    prediccion = predecir(guardado, features)
    historial = features[["previas_origen", "previas_destino", "blanqueo_previo_origen", "blanqueo_previo_destino"]]
    return transacciones.join(historial).join(prediccion)


def resumen_lote(guardado: dict, resultado: pd.DataFrame) -> dict:
    """Cuántas alertas hay y, si el csv trae la etiqueta real, cómo lo ha hecho el modelo."""
    resumen = {"transacciones": len(resultado), "alertas": int(resultado["alerta"].sum()),
               "umbral": guardado["umbral"], "evaluacion": None}
    if "es_blanqueo" in resultado.columns:
        resumen["evaluacion"] = evaluar(resultado["es_blanqueo"].to_numpy(),
                                        resultado["probabilidad"].to_numpy(), guardado["umbral"])
    return resumen


def fila_a_json(fila: pd.Series) -> dict:
    """La transacción con lo que ha dicho el modelo, para devolverla en la API."""
    datos = a_json(fila)
    datos["probabilidad"] = float(fila["probabilidad"])
    datos["alerta"] = bool(fila["alerta"])
    for campo in ["previas_origen", "previas_destino", "blanqueo_previo_origen", "blanqueo_previo_destino"]:
        datos[campo] = int(fila[campo])
    return datos


def anadir_etiqueta(historial: dict, transaccion: pd.DataFrame, es_blanqueo: bool) -> None:
    """Mete en el historial una transacción ya revisada por un analista.

    Suma una transacción previa a las dos cuentas y, si era blanqueo, también un blanqueo previo.
    """
    origen, destino = cuentas(transaccion)
    for cuenta in [origen.iloc[0], destino.iloc[0]]:
        historial["transacciones"][cuenta] = historial["transacciones"].get(cuenta, 0) + 1
        if es_blanqueo:
            historial["blanqueo"][cuenta] = historial["blanqueo"].get(cuenta, 0) + 1


def leer_etiqueta(datos) -> tuple[pd.DataFrame, bool]:
    """Valida el json de una etiqueta, la transacción más es_blanqueo (0 o 1)."""
    transaccion = validar_transaccion(datos)
    es_blanqueo = datos.get("es_blanqueo")
    if es_blanqueo not in (0, 1) or isinstance(es_blanqueo, float):
        raise EntradaInvalida("El campo es_blanqueo tiene que ser 0 o 1")
    return transaccion, bool(es_blanqueo)


def guardar_etiqueta(path: Path, datos: dict) -> None:
    """Apunta la etiqueta en un jsonl para no perderla si se reinicia el servicio."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(datos, ensure_ascii=False) + "\n")


def cargar_etiquetas(path: Path, historial: dict) -> set[str]:
    """Vuelve a meter en el historial las etiquetas guardadas y devuelve las claves de las transacciones.

    Las líneas que no valen o que repiten una transacción ya cargada se saltan.
    """
    confirmadas = set()
    if not path.exists():
        return confirmadas
    for numero, linea in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            transaccion, es_blanqueo = leer_etiqueta(json.loads(linea))
        except (json.JSONDecodeError, EntradaInvalida) as e:
            logger.warning("etiqueta_descartada linea=%d causa=%s", numero, e)
            continue
        k = clave(a_json(transaccion.iloc[0]))
        if k in confirmadas:
            logger.warning("etiqueta_repetida linea=%d", numero)
            continue
        confirmadas.add(k)
        anadir_etiqueta(historial, transaccion, es_blanqueo)
    return confirmadas
