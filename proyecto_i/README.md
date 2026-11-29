**Proyecto I - Programación avanzada en Python**

![CI](https://github.com/adriancalderoncan/dsia-26-27-calderon-adrian/actions/workflows/ci.yml/badge.svg)

Dos pipelines con la misma forma (carga, validación, métricas y CLI), cada uno con sus tests:

Parte A (ventas_app): calidad de datos del ventas.csv del curso.

Parte B (aml_app): transacciones bancarias de IBM para detectar blanqueo de dinero. Es el mismo dataset que uso en el Proyecto II y en el III.

**Estructura**

ventas_app/ y aml_app/: un paquete por parte, cada uno con loader.py, validator.py, metrics.py y cli.py

tests/ventas/ y tests/aml/: los tests de cada parte (loader, validator, metrics y cli)

data/: ventas.csv y transacciones_muestra.csv

pytest.ini: configuración de pytest del proyecto

El workflow de CI está en .github/workflows/ci.yml en la raíz del repositorio y el requirements.txt también está en la raíz.

**Instalación**

Desde la raíz del repositorio:

py -3.13 -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

Todos los comandos de abajo se lanzan desde la carpeta proyecto_i (cd proyecto_i).

**Parte A - Pipeline de ventas**

python -m ventas_app.cli --input data/ventas.csv --output salida/ventas/ventas_limpias.csv

Una venta es válida si unidades y precio_unitario son números mayores que 0. Si falta alguna columna salta ValidationError y si el fichero no existe DataLoadError. En los dos casos el programa termina con código 2.

Guarda las ventas válidas (con la columna importe) y un calidad_datos.json en la misma carpeta. Por pantalla saca el importe por región, el top 3 de productos y los clientes con más de una compra.

Con el ventas.csv del curso salen 140 válidas y 10 inválidas.

**Parte B - Pipeline de transacciones (blanqueo de dinero)**

python -m aml_app.cli --input data/transacciones_muestra.csv --output-dir salida/aml

En --output-dir deja transacciones_validas.csv, transacciones_invalidas.csv (con una columna motivo que dice qué regla no cumple) y metricas.json.

También funciona con el fichero completo si se descarga (ver abajo):

python -m aml_app.cli --input ../Datos/ibm_transactions/HI-Small_Trans.csv --output-dir salida/aml_completo

**Dataset de la Parte B**

Al principio usé un dataset de Kaggle sobre sueño y uso del móvil, pero el profesor me dijo que no era adecuado y lo he cambiado por este.

Nombre: IBM Transactions for Anti Money Laundering (AML)

Autores: Erik Altman y otros (IBM Research). Artículo: Realistic Synthetic Financial Transactions for Anti-Money Laundering Models, NeurIPS 2023 (https://arxiv.org/abs/2306.16424)

URL: https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml

Licencia: Community Data License Agreement - Sharing 1.0 (https://cdla.dev/sharing-1-0/). Se puede usar y compartir, y la muestra que hay en data/ mantiene la misma licencia.

Fecha de descarga: 11/11/2026 (versión 8, actualizada en Kaggle el 08/07/2025)

El dataset tiene 6 ficheros de transacciones (HI y LI, small, medium y large) que suman unos 40 GB. Solo uso HI-Small_Trans.csv (476 MB, 5.078.345 transacciones del 1 al 18 de septiembre de 2022, 5.177 de blanqueo, más o menos 1 de cada 981).

Como es demasiado grande para GitHub, en el repo solo está data/transacciones_muestra.csv, 5000 transacciones (200 de blanqueo y 4800 normales). La muestra se crea con proyecto_ii/crear_muestra.py y coge las transacciones del último 20% del tiempo. He puesto más blanqueo del que hay en realidad (4% en vez de 0,1%) para que las métricas de la muestra tengan casos de blanqueo.

Para tener el fichero completo hay que descargar HI-Small_Trans.csv de Kaggle y dejarlo en Datos/ibm_transactions/ (está en el .gitignore).

Lo he elegido porque es un problema real de los bancos (detectar blanqueo entre millones de transacciones normales) y sirve para entrenar un modelo de clasificación en el Proyecto II. Los datos son sintéticos (los genera un simulador de IBM), porque los datos reales de bancos no se pueden publicar, pero es un dataset de referencia que se usa en artículos de investigación.

Columnas: Timestamp, From Bank, Account, To Bank, Account, Amount Received, Receiving Currency, Amount Paid, Payment Currency, Payment Format e Is Laundering. La columna Account está dos veces (cuenta de origen y de destino), por eso el loader las renombra todas en castellano (fecha, banco_origen, cuenta_origen, banco_destino, cuenta_destino, importe_recibido, moneda_recibida, importe_pagado, moneda_pago, formato_pago y es_blanqueo). Los bancos y las cuentas se leen como texto para no perder los ceros de delante.

**Reglas de validación (aml_app/validator.py)**

Si falta alguna de las 11 columnas salta ValidationError. Después cada transacción se comprueba con estas reglas y si no cumple alguna va a inválidas con el motivo de la primera que falla:

1. Sin valores nulos. Si en un importe hay texto también cuenta como nulo.

2. Fecha con el formato del dataset (2022/09/01 00:20).

3. Importe pagado e importe recibido mayores que 0.

4. Moneda de pago y moneda recibida dentro de las 15 que hay en el dataset.

5. Formato de pago conocido (ACH, Bitcoin, Cash, Cheque, Credit Card, Reinvestment o Wire).

6. Is Laundering solo puede ser 0 o 1.

7. Si se paga y se recibe en la misma moneda el importe tiene que ser el mismo.

8. Sin transacciones repetidas (se queda la primera).

En la muestra salen las 5000 válidas. Con el fichero completo salen 5.078.336 válidas y 9 inválidas, todas por estar repetidas. Las demás reglas se prueban en los tests con transacciones fabricadas que no las cumplen.

**Métricas (aml_app/metrics.py)**

Porcentaje de blanqueo según el formato de pago.

Porcentaje de blanqueo según la moneda en la que se paga.

Los 5 bancos de origen con más transacciones de blanqueo.

Porcentaje de transacciones que cambian de moneda, en las normales y en las de blanqueo.

Resultados con el fichero completo:

El 0,75% de las transferencias ACH son blanqueo, frente al 0,04% o menos del resto de formatos. 4.483 de las 5.177 transacciones de blanqueo son ACH, y en Reinvestment y Wire no hay ninguna.

La moneda con más blanqueo es el riyal saudí (0,42%), el resto está entre el 0,04% y el 0,12%.

El banco 070 es el origen de 633 transacciones de blanqueo, muchísimas más que el segundo (012 con 72).

Ninguna transacción de blanqueo cambia de moneda, mientras que en las normales lo hace un 1,42%.

**Tests**

pytest -q

pytest -q -m "not integration"

pytest --cov=ventas_app --cov=aml_app --cov-report=term-missing --cov-fail-under=60

Hay tests de loader, validator, metrics y cli en las dos partes (tests/ventas y tests/aml). Casi todos usan datos en memoria (fixtures) o tmp_path. Los dos marcados como integration leen los ficheros reales de data/: el de ventas comprueba 140 válidas y 10 inválidas y el de transacciones 5000 válidas con 200 de blanqueo.

**CI**

Workflow: .github/workflows/ci.yml (en la raíz del repositorio, uno solo para todo el repo)

En cada push a main y en cada pull request instala el requirements.txt con Python 3.12 y en la carpeta proyecto_i lanza pytest con cobertura de ventas_app y aml_app. Si falla algún test o la cobertura baja del 60% se pone en rojo.

Último run en verde: https://github.com/adriancalderoncan/dsia-26-27-calderon-adrian/actions/runs/45062859490
