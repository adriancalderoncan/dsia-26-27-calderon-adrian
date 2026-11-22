"""Reglas de validación de las transacciones.

Cada fila inválida se guarda con una columna motivo que dice la primera regla que no cumple.
"""

import pandas as pd

COLUMNAS_OBLIGATORIAS = [
    "fecha", "banco_origen", "cuenta_origen", "banco_destino", "cuenta_destino",
    "importe_recibido", "moneda_recibida", "importe_pagado", "moneda_pago",
    "formato_pago", "es_blanqueo",
]

FORMATO_FECHA = "%Y/%m/%d %H:%M"

MONEDAS = {
    "US Dollar", "Euro", "Swiss Franc", "Yuan", "Shekel", "Rupee", "UK Pound", "Yen",
    "Ruble", "Bitcoin", "Canadian Dollar", "Australian Dollar", "Mexican Peso",
    "Saudi Riyal", "Brazil Real",
}

FORMATOS_PAGO = {"ACH", "Bitcoin", "Cash", "Cheque", "Credit Card", "Reinvestment", "Wire"}


class ValidationError(Exception):
    """El fichero no tiene las columnas que se esperan."""


def validar_transacciones(transacciones: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separa las transacciones en validas y errores.

    Las reglas van en este orden
      1. sin valores nulos (un texto en un importe cuenta como nulo)
      2. fecha con el formato del dataset (2022/09/01 00:20)
      3. importes mayores que 0
      4. monedas conocidas
      5. formato de pago conocido
      6. es_blanqueo solo puede ser 0 o 1
      7. si se paga y se recibe en la misma moneda el importe tiene que ser el mismo
      8. transacciones repetidas (se queda la primera)

    Lanza ValidationError si falta alguna columna obligatoria.
    """
    faltan = [col for col in COLUMNAS_OBLIGATORIAS if col not in transacciones.columns]
    if faltan:
        raise ValidationError(f"Faltan columnas: {faltan}")

    df = transacciones[COLUMNAS_OBLIGATORIAS].copy()
    for col in ["importe_recibido", "importe_pagado", "es_blanqueo"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    fecha = pd.to_datetime(df["fecha"], format=FORMATO_FECHA, errors="coerce")
    misma_moneda = df["moneda_pago"] == df["moneda_recibida"]

    comprobaciones = [
        (df.isna().any(axis=1), "valores nulos"),
        (fecha.isna(), "fecha con formato incorrecto"),
        ((df["importe_pagado"] <= 0) | (df["importe_recibido"] <= 0), "importe menor o igual que 0"),
        (~df["moneda_pago"].isin(MONEDAS) | ~df["moneda_recibida"].isin(MONEDAS), "moneda desconocida"),
        (~df["formato_pago"].isin(FORMATOS_PAGO), "formato de pago desconocido"),
        (~df["es_blanqueo"].isin([0, 1]), "es_blanqueo distinto de 0 o 1"),
        (misma_moneda & (df["importe_pagado"] != df["importe_recibido"]), "misma moneda con importes distintos"),
        (df.duplicated(keep="first"), "transaccion repetida"),
    ]

    motivo = pd.Series("", index=df.index)
    for es_mala, texto in comprobaciones:
        motivo[es_mala & (motivo == "")] = texto

    validos = df[motivo == ""].copy()
    validos["fecha"] = fecha[motivo == ""]
    validos["es_blanqueo"] = validos["es_blanqueo"].astype(int)
    errores = df[motivo != ""].copy()
    errores["motivo"] = motivo[motivo != ""]
    return validos, errores
