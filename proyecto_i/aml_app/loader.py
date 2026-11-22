"""Carga del csv de transacciones de IBM."""

from pathlib import Path

import pandas as pd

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

# los bancos y las cuentas como texto para no perder los ceros de delante
COLUMNAS_TEXTO = ["From Bank", "Account", "To Bank", "Account.1"]


class DataLoadError(Exception):
    """No se ha podido leer el fichero de entrada."""


def load(path: Path) -> pd.DataFrame:
    """Lee el csv de transacciones y pone los nombres de columna en castellano.

    Lanza DataLoadError si el fichero no existe, no es un csv o está vacío.
    """
    if not path.exists():
        raise DataLoadError(f"No existe el fichero: {path}")
    if path.suffix.lower() != ".csv":
        raise DataLoadError(f"Solo se aceptan ficheros .csv: {path}")
    try:
        df = pd.read_csv(path, dtype={col: str for col in COLUMNAS_TEXTO})
    except pd.errors.EmptyDataError as e:
        raise DataLoadError(f"El fichero está vacío: {path}") from e
    return df.rename(columns=COLUMNAS)
