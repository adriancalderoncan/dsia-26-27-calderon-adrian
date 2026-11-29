"""Carga y limpieza de las transacciones de IBM."""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# nombres del csv original y como los llamo yo
# la segunda columna Account pandas la lee como Account.1
COLUMNAS = {
    "Timestamp": "fecha",
    "From Bank": "banco_origen",
    "Account": "cuenta_origen",
    "To Bank": "banco_destino",
    "Account.1": "cuenta_destino",
    "Amount Received": "importe_recibido",
    "Receiving Currency": "moneda_recibida",
    "Amount Paid": "importe_pagado",
    "Payment Currency": "moneda_pago",
    "Payment Format": "formato_pago",
    "Is Laundering": "es_blanqueo",
}

# es_blanqueo no hace falta para predecir, solo para entrenar y evaluar
OBLIGATORIAS = [col for col in COLUMNAS.values() if col != "es_blanqueo"]


class DatosError(Exception):
    """El fichero de entrada no se puede usar."""


def cargar_transacciones(path: Path) -> pd.DataFrame:
    """Lee el csv, renombra las columnas y quita las filas que no se pueden usar.

    Lanza DatosError si el fichero no existe, no es un csv, está vacío o le faltan columnas.
    """
    if not path.exists():
        raise DatosError(f"No existe el fichero: {path}")
    if path.suffix.lower() != ".csv":
        raise DatosError(f"Solo se aceptan ficheros .csv: {path}")
    texto = {"From Bank": str, "Account": str, "To Bank": str, "Account.1": str}
    try:
        df = pd.read_csv(path, dtype=texto)
    except pd.errors.EmptyDataError as e:
        raise DatosError(f"El fichero está vacío: {path}") from e

    df = df.rename(columns=COLUMNAS)
    faltan = [col for col in OBLIGATORIAS if col not in df.columns]
    if faltan:
        raise DatosError(f"Faltan columnas: {faltan}")

    df["fecha"] = pd.to_datetime(df["fecha"], format="%Y/%m/%d %H:%M", errors="coerce")
    for col in ["importe_recibido", "importe_pagado"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "es_blanqueo" in df.columns:
        # si la etiqueta viene mal no se puede entrenar ni evaluar con ella
        etiqueta = pd.to_numeric(df["es_blanqueo"], errors="coerce")
        if not etiqueta.isin([0, 1]).all():
            raise DatosError("La columna Is Laundering solo puede tener 0 o 1")
        df["es_blanqueo"] = etiqueta.astype(int)

    # fuera las filas con nulos, fechas mal o importes que no sean positivos
    malas = df[OBLIGATORIAS].isna().any(axis=1) | (df["importe_pagado"] <= 0) | (df["importe_recibido"] <= 0)
    if malas.any():
        logger.warning("Se descartan %d filas con datos que no se pueden usar", malas.sum())
    return df[~malas].reset_index(drop=True)
