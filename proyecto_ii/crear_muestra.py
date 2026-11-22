"""Crea la muestra pequeña del dataset de IBM que se sube al repo.

Uso (desde la carpeta del repo)
    python proyecto_ii/crear_muestra.py

Coge las transacciones del último 20% del tiempo (las que el modelo no ve al entrenar),
200 de blanqueo y 4800 normales, y guarda la misma muestra en proyecto_i y en proyecto_ii.
"""

from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
ORIGEN = REPO / "Datos" / "ibm_transactions" / "HI-Small_Trans.csv"
DESTINOS = [
    REPO / "proyecto_i" / "data" / "transacciones_muestra.csv",
    REPO / "proyecto_ii" / "data" / "muestra.csv",
]
N_BLANQUEO = 200
N_NORMALES = 4800
SEMILLA = 42


def main():
    df = pd.read_csv(ORIGEN, dtype=str)
    cabecera = list(pd.read_csv(ORIGEN, nrows=0).columns)

    # mismo filtro y mismo orden que en el entrenamiento
    fecha = pd.to_datetime(df["Timestamp"], format="%Y/%m/%d %H:%M")
    df = df[fecha < "2022-09-11"]
    df = df.loc[fecha[df.index].sort_values(kind="stable").index]
    test = df.iloc[int(len(df) * 0.8):]

    blanqueo = test[test["Is Laundering"] == "1"].sample(N_BLANQUEO, random_state=SEMILLA)
    normales = test[test["Is Laundering"] == "0"].sample(N_NORMALES, random_state=SEMILLA)
    elegidas = blanqueo.index.union(normales.index)
    muestra = test[test.index.isin(elegidas)]

    # el csv original tiene dos columnas que se llaman Account
    muestra.columns = [c.replace("Account.1", "Account") for c in cabecera]
    for destino in DESTINOS:
        destino.parent.mkdir(parents=True, exist_ok=True)
        muestra.to_csv(destino, index=False)
        print(f"Guardada {destino} con {len(muestra)} filas")


if __name__ == "__main__":
    main()
