import pandas as pd
import pytest


def transaccion(cuenta="800000001", **cambios):
    """Una transaccion valida ya con los nombres en castellano. Con cambios se modifica lo que haga falta."""
    fila = {
        "fecha": "2022/09/01 10:00",
        "banco_origen": "010",
        "cuenta_origen": cuenta,
        "banco_destino": "020",
        "cuenta_destino": "800000099",
        "importe_recibido": 100.0,
        "moneda_recibida": "US Dollar",
        "importe_pagado": 100.0,
        "moneda_pago": "US Dollar",
        "formato_pago": "Cheque",
        "es_blanqueo": 0,
    }
    fila.update(cambios)
    return fila


@pytest.fixture
def crear_transaccion():
    """Devuelve la funcion transaccion para crear filas dentro de los tests."""
    return transaccion


@pytest.fixture
def transacciones_validas():
    """4 transacciones validas pensadas para saber el resultado de las metricas."""
    return pd.DataFrame([
        transaccion("800000001", formato_pago="ACH", banco_origen="010", es_blanqueo=1),
        transaccion("800000002", formato_pago="ACH", banco_origen="010", es_blanqueo=0),
        transaccion("800000003", formato_pago="Cheque", banco_origen="030", es_blanqueo=1,
                    moneda_pago="Euro", importe_pagado=90.0),
        transaccion("800000004", formato_pago="Wire", banco_origen="040", es_blanqueo=0),
    ])


@pytest.fixture
def csv_original(tmp_path, transacciones_validas):
    """Las transacciones validas guardadas con las cabeceras del csv de IBM (con Account repetida)."""
    cabecera = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
                "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]
    df = transacciones_validas.copy()
    df.columns = cabecera
    fichero = tmp_path / "transacciones.csv"
    df.to_csv(fichero, index=False)
    return fichero
