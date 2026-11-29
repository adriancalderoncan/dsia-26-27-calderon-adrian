"""Validación de las transacciones que llegan en json.

Una transacción válida acaba en un DataFrame igual que el que devuelve aml.datos.cargar_transacciones,
así el resto del código del Proyecto II se usa sin cambiar nada.
"""

import json
import math
from datetime import datetime

import pandas as pd
from aml.datos import OBLIGATORIAS

from .errores import EntradaInvalida

FORMATO_FECHA = "%Y/%m/%d %H:%M"
CAMPOS_TEXTO = ["banco_origen", "cuenta_origen", "banco_destino", "cuenta_destino",
                "moneda_recibida", "moneda_pago", "formato_pago"]
CAMPOS_IMPORTE = ["importe_recibido", "importe_pagado"]


def validar_transaccion(datos) -> pd.DataFrame:
    """Comprueba el json de una transacción y lo pasa a un DataFrame de una fila.

    Lanza EntradaInvalida con un mensaje que dice qué campo está mal.
    """
    if not isinstance(datos, dict):
        raise EntradaInvalida("El cuerpo tiene que ser un objeto json con la transacción")
    faltan = [campo for campo in OBLIGATORIAS if campo not in datos]
    if faltan:
        raise EntradaInvalida(f"Faltan campos {faltan}")

    fila = {}
    for campo in CAMPOS_TEXTO:
        valor = datos[campo]
        # los bancos llevan ceros delante (070), si llegan como numero se pierden y no se encuentra el historial
        if not isinstance(valor, str) or not valor.strip():
            raise EntradaInvalida(f"El campo {campo} tiene que ser un texto no vacío")
        fila[campo] = valor.strip()

    for campo in CAMPOS_IMPORTE:
        valor = datos[campo]
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or valor <= 0:
            raise EntradaInvalida(f"El campo {campo} tiene que ser un número mayor que 0")
        fila[campo] = float(valor)

    try:
        fila["fecha"] = datetime.strptime(str(datos["fecha"]), FORMATO_FECHA)
    except ValueError:
        raise EntradaInvalida("La fecha tiene que ir con el formato 2022/09/01 14:30") from None

    return pd.DataFrame([fila])


def validar_varias(lista) -> pd.DataFrame:
    """Valida una lista de transacciones y las junta en un DataFrame, en el mismo orden."""
    filas = []
    for i, datos in enumerate(lista, start=1):
        try:
            filas.append(validar_transaccion(datos))
        except EntradaInvalida as e:
            raise EntradaInvalida(f"Transacción {i}: {e.mensaje}") from None
    transacciones = pd.concat(filas, ignore_index=True)
    # si todas traen la etiqueta real se guarda para poder comparar con lo que dice el modelo
    etiquetas = [datos.get("es_blanqueo") for datos in lista]
    if all(e in (0, 1) and not isinstance(e, (bool, float)) for e in etiquetas):
        transacciones["es_blanqueo"] = etiquetas
    return transacciones


def clave(datos: dict) -> str:
    """Identifica una transacción por todos sus campos, sirve para no etiquetarla dos veces."""
    return json.dumps([datos[campo] for campo in CAMPOS_TEXTO + ["fecha"] + CAMPOS_IMPORTE])


def a_json(transaccion: pd.Series) -> dict:
    """Una fila de transacciones otra vez en json, con la fecha en el mismo formato que la entrada."""
    datos = {campo: transaccion[campo] for campo in CAMPOS_TEXTO}
    datos["fecha"] = transaccion["fecha"].strftime(FORMATO_FECHA)
    for campo in CAMPOS_IMPORTE:
        datos[campo] = float(transaccion[campo])
    if "es_blanqueo" in transaccion:
        datos["es_blanqueo"] = int(transaccion["es_blanqueo"])
    return datos
