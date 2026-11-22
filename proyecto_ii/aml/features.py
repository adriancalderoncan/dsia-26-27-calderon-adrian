"""Variables que usa el modelo.

Unas salen de la propia transacción y otras del historial de las dos cuentas
(cuantas transacciones han hecho antes y en cuantas de blanqueo han participado).
"""

import numpy as np
import pandas as pd

CATEGORICAS = ["formato_pago", "moneda_pago", "moneda_recibida"]
NUMERICAS = ["misma_moneda", "mismo_banco", "misma_cuenta", "importe_log", "hora",
             "previas_origen", "previas_destino", "blanqueo_previo_origen", "blanqueo_previo_destino"]


def cuentas(t: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Las cuentas de origen y destino con su banco delante para que no se repitan entre bancos."""
    return t["banco_origen"] + "_" + t["cuenta_origen"], t["banco_destino"] + "_" + t["cuenta_destino"]


def crear_historial(t: pd.DataFrame) -> dict:
    """Por cada cuenta cuantas transacciones tiene y en cuantas de blanqueo ha participado (como origen o destino)."""
    origen, destino = cuentas(t)
    todas = pd.concat([origen, destino], ignore_index=True)
    blanqueo = pd.concat([t["es_blanqueo"], t["es_blanqueo"]], ignore_index=True)
    por_cuenta = blanqueo.groupby(todas).sum()
    return {
        "transacciones": todas.value_counts(),
        # solo guardo las cuentas con blanqueo para que el fichero pese menos
        "blanqueo": por_cuenta[por_cuenta > 0],
    }


def variables_historial(t: pd.DataFrame, historial: dict | None, con_etiquetas: bool) -> pd.DataFrame:
    """Lo que trae el historial mas lo que va pasando dentro del propio lote, siempre mirando solo hacia atras.

    Las etiquetas del lote solo se usan al entrenar (con_etiquetas), al predecir no se conocen.
    """
    origen, destino = cuentas(t)
    n = len(t)
    eventos = pd.DataFrame({
        "cuenta": pd.concat([origen, destino], ignore_index=True),
        "fecha": pd.concat([t["fecha"], t["fecha"]], ignore_index=True),
        "blanqueo": np.tile(t["es_blanqueo"].to_numpy(), 2) if con_etiquetas else 0,
    })
    # en orden de fecha para contar solo lo de antes
    eventos = eventos.sort_values("fecha", kind="stable")
    grupos = eventos.groupby("cuenta")
    eventos["previas"] = grupos.cumcount()
    eventos["blanqueo_previo"] = grupos["blanqueo"].cumsum() - eventos["blanqueo"]
    if historial is not None:
        eventos["previas"] += eventos["cuenta"].map(historial["transacciones"]).fillna(0)
        eventos["blanqueo_previo"] += eventos["cuenta"].map(historial["blanqueo"]).fillna(0)
    eventos = eventos.sort_index()

    # las n primeras filas son las cuentas de origen y las siguientes las de destino
    return pd.DataFrame({
        "previas_origen": eventos["previas"].to_numpy()[:n],
        "previas_destino": eventos["previas"].to_numpy()[n:],
        "blanqueo_previo_origen": eventos["blanqueo_previo"].to_numpy()[:n],
        "blanqueo_previo_destino": eventos["blanqueo_previo"].to_numpy()[n:],
    }, index=t.index)


def crear_features(transacciones: pd.DataFrame, historial: dict | None = None,
                   con_etiquetas: bool = False) -> pd.DataFrame:
    """Saca las variables del modelo a partir de las transacciones ya cargadas."""
    t = transacciones
    fila = pd.DataFrame({
        "formato_pago": t["formato_pago"],
        "moneda_pago": t["moneda_pago"],
        "moneda_recibida": t["moneda_recibida"],
        "misma_moneda": (t["moneda_pago"] == t["moneda_recibida"]).astype(int),
        "mismo_banco": (t["banco_origen"] == t["banco_destino"]).astype(int),
        "misma_cuenta": (t["cuenta_origen"] == t["cuenta_destino"]).astype(int),
        # los importes van de centimos a billones asi que mejor en logaritmo
        "importe_log": np.log10(t["importe_pagado"]),
        "hora": t["fecha"].dt.hour,
    })
    return fila.join(variables_historial(t, historial, con_etiquetas))
