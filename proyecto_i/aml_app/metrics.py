"""Métricas sobre las transacciones válidas."""

import pandas as pd

TOP_BANCOS = 5
DECIMALES = 2


def _resumen_por(validos: pd.DataFrame, columna: str) -> pd.DataFrame:
    """Transacciones, casos de blanqueo y porcentaje de blanqueo para cada valor de la columna."""
    resumen = validos.groupby(columna).agg(
        transacciones=("es_blanqueo", "count"),
        blanqueo=("es_blanqueo", "sum"),
    )
    resumen["pct_blanqueo"] = (resumen["blanqueo"] / resumen["transacciones"] * 100).round(DECIMALES)
    return resumen.sort_values("pct_blanqueo", ascending=False)


def blanqueo_por_formato(validos: pd.DataFrame) -> pd.DataFrame:
    """Porcentaje de blanqueo según el formato de pago (más blanqueo primero)."""
    return _resumen_por(validos, "formato_pago")


def blanqueo_por_moneda(validos: pd.DataFrame) -> pd.DataFrame:
    """Porcentaje de blanqueo según la moneda en la que se paga."""
    return _resumen_por(validos, "moneda_pago")


def bancos_con_mas_blanqueo(validos: pd.DataFrame) -> pd.Series:
    """Los bancos de origen con más transacciones de blanqueo."""
    blanqueo = validos[validos["es_blanqueo"] == 1]
    return blanqueo["banco_origen"].value_counts().head(TOP_BANCOS)


def pct_cambio_moneda(validos: pd.DataFrame) -> pd.Series:
    """Porcentaje de transacciones que cambian de moneda, en las normales y en las de blanqueo."""
    cambia = validos["moneda_pago"] != validos["moneda_recibida"]
    tipo = validos["es_blanqueo"].map({0: "normal", 1: "blanqueo"})
    return (cambia.groupby(tipo).mean() * 100).round(DECIMALES)
