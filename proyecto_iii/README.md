**Proyecto III - Desarrollo End-to-End**

![CI](https://github.com/adriancalderoncan/dsia-26-27-calderon-adrian/actions/workflows/ci.yml/badge.svg)

Servicio web para detectar transacciones de blanqueo de dinero. Lleva a producción lo del Proyecto II: una API con Flask y un dashboard web que usan el modelo de scikit-learn y el cliente de Hugging Face del II, más logs, métricas, manejo de errores y todo preparado para desplegar en Render.

No se reescribe el núcleo. El paquete aml de proyecto_ii (datos, features, modelo, pipeline y hf_client) se importa tal cual y aquí solo está lo nuevo.

Versión: 0.9.0-rc1 (release candidate, ver RELEASE.md)

**Flujo**

transacciones (csv de IBM o json de una transacción) → validación (entrada.py o aml.datos) → variables de la transacción y del historial de las cuentas (aml.features) → modelo sklearn y umbral (aml.modelo) → alerta → explicación con el LLM (ia.py sobre aml.hf_client, con timeout) → respuesta de la API → dashboard

Por debajo de todo van los logs con request_id y las métricas en memoria (monitor.py), que se ven en el dashboard y en /health.

Qué es cada cosa:

Datos: data/muestra.csv del Proyecto II (5000 transacciones) y los csv que se suban al dashboard. El fichero completo de 5 millones solo hace falta para entrenar.

Proceso: el modelo se entrena por lotes con aml.train (fuera del servicio). El servicio analiza cada transacción en el momento (POST /analyze), varias elegidas a la vez (POST /analyze/varias) o un lote entero (POST /lote).

Almacenamiento: el modelo con su umbral y el historial de las cuentas en proyecto_ii/modelos/modelo.joblib. Las etiquetas que confirma el analista se apuntan en salida/etiquetas.jsonl.

Decisión: el modelo da la probabilidad y el umbral decide la alerta. El servicio no bloquea nada, solo avisa. Es el analista el que mira la explicación y confirma si era blanqueo o no, y eso actualiza el historial de las cuentas.

**Estructura**

servicio/app.py: la API con Flask (rutas, request_id, manejo de errores y logs)

servicio/entrada.py: valida el json de una transacción y lo deja igual que lo deja aml.datos

servicio/analisis.py: predice con el modelo del II y actualiza el historial de las cuentas con las etiquetas

servicio/ia.py: borde de la IA, llama a aml.hf_client con timeout y traduce sus errores a códigos HTTP

servicio/errores.py: los errores del servicio con su código HTTP

servicio/monitor.py: contadores, latencias, últimas alertas y últimas líneas del log

servicio/config.py: la configuración, sale de variables de entorno

servicio/templates y servicio/static: el dashboard (html, css y js)

wsgi.py: punto de entrada para gunicorn

scripts/smoke_test.sh: smoke test con curl contra el servicio (local o Render)

scripts/transaccion_alerta.json y transaccion_normal.json: transacciones de ejemplo para probar con curl

requirements.txt: solo lo que hace falta para arrancar el servicio (lo usa Render)

tests/: los tests con pytest

../render.yaml: el Blueprint de Render (tiene que estar en la raíz del repo)

**Contratos**

Entrada de POST /analyze: un json con fecha (formato 2022/09/01 14:30), banco_origen, cuenta_origen, banco_destino, cuenta_destino (texto, no número, porque los bancos llevan ceros delante como 070), importe_pagado, importe_recibido (números mayores que 0), moneda_pago, moneda_recibida y formato_pago (texto). Son las columnas del csv de IBM con los nombres en castellano del Proyecto II. Opcional explicar (true o false, por defecto true).

Salida de POST /analyze: los mismos campos más request_id, probabilidad, alerta (true o false), umbral, previas_origen, previas_destino, blanqueo_previo_origen, blanqueo_previo_destino, explicacion (null si no hay alerta o explicar es false, si no proveedor, modelo, texto y latencia_ms), proveedor y version.

Errores: siempre {"error": {"codigo": ..., "mensaje": ..., "request_id": ...}}, nunca la traza.

Proveedor de IA por defecto: mock. Hugging Face solo si se pone PROVEEDOR_IA=hf y HF_TOKEN.

Demo lista: arrancar la API, abrir el dashboard y pasar el smoke test (los comandos están abajo). Funciona en un clon limpio sin ninguna clave.

**Instalación**

Desde la raíz del repositorio:

py -3.13 -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

Si ya estaba el venv del Proyecto II solo hace falta volver a lanzar el pip install (se han añadido Flask y gunicorn).

**Entrenar e inferir**

El entrenamiento y el pipeline por lotes son los del Proyecto II y no cambian (ver proyecto_ii/README.md). Desde la carpeta proyecto_ii:

python -m aml.train --input ../Datos/ibm_transactions/HI-Small_Trans.csv

python -m aml.pipeline --input data/muestra.csv --output-dir salida

El servicio carga el modelo.joblib que deja aml.train, así que si se vuelve a entrenar basta con reiniciar el servicio.

**Arrancar la API y el dashboard**

Desde la carpeta proyecto_iii (cd proyecto_iii):

python -m servicio.app

Escucha en http://127.0.0.1:8000 (se cambia con la variable PORT). La API y el dashboard van en el mismo servicio, el dashboard está en http://127.0.0.1:8000/ y todo lo que enseña lo pide a la API con fetch cada 5 segundos, no hay nada fijo en la página.

Pruebas con curl (en PowerShell hay que poner curl.exe):

curl.exe http://127.0.0.1:8000/health

curl.exe -X POST http://127.0.0.1:8000/analyze -H "Content-Type: application/json" -d "@scripts/transaccion_alerta.json"

curl.exe -X POST http://127.0.0.1:8000/analyze -H "Content-Type: application/json" -d "@scripts/transaccion_normal.json"

curl.exe -X POST http://127.0.0.1:8000/lote -F explicar=3

Smoke test (desde Git Bash):

bash scripts/smoke_test.sh http://127.0.0.1:8000

En Windows gunicorn no funciona, por eso en local se usa el servidor de Flask (sin debug). En Render se usa gunicorn (ver Despliegue).

**Endpoints**

| Ruta | Qué hace |
| --- | --- |
| GET / | dashboard |
| GET /health | estado del servicio, ok o degraded con los checks de modelo, muestra y proveedor |
| POST /analyze | analiza una transacción y explica la alerta con el LLM |
| POST /analyze/varias | analiza juntas de 1 a 50 transacciones (json con la lista transacciones y explicar de 0 a 10), devuelve el resultado de cada una en el mismo orden y, si todas traen es_blanqueo, cuántas acierta |
| POST /lote | analiza un csv subido (campo fichero) o la muestra si no se sube nada, explica las primeras alertas (campo explicar, de 0 a 10) y si el csv trae Is Laundering calcula precisión, recall y F1 |
| POST /etiquetas | el analista confirma si una transacción era blanqueo (la transacción más es_blanqueo 0 o 1) y se actualiza el historial de las cuentas. Cada transacción se etiqueta una vez, si se repite da 409 |
| GET /muestra | transacciones al azar de la muestra (n y solo_blanqueo=1) |
| GET /metricas | peticiones, códigos HTTP, latencias de la API y del LLM, alertas, lotes y datos del modelo |
| GET /alertas | las últimas 50 alertas, con confirmada true si ya están etiquetadas |
| GET /logs | las últimas líneas del log |

/health no llama a la IA ni lee ficheros. Mira si el modelo y la muestra se cargaron al arrancar y cómo acabó la última llamada al LLM. Si falta el modelo o la muestra devuelve 503 con status degraded, así Render no da por bueno un deploy que no puede predecir. Si solo falla el LLM devuelve 200 con status degraded, porque las predicciones siguen funcionando y no tiene sentido que Render reinicie el servicio en bucle.

**Errores**

| Qué pasa | Código | Log |
| --- | --- | --- |
| Falta un campo, tipo mal, fecha mal, csv que no vale | 400 entrada_invalida | WARNING |
| Ruta que no existe | 404 | WARNING |
| No se ha podido cargar el modelo o la muestra | 503 no_disponible | ERROR |
| El LLM devuelve error después de los reintentos (429, 5xx) | 502 ia_error | ERROR |
| El LLM no está disponible (sin crédito 402, token mal) | 503 ia_no_disponible | ERROR |
| El LLM no responde antes de TIMEOUT_IA | 504 ia_timeout | ERROR |
| Error inesperado | 500 error_interno (la traza solo en el log) | ERROR |

En /analyze, si hay alerta y falla el LLM se devuelve el error porque no se puede dar la respuesta completa. Si solo se quiere el modelo se manda explicar false. En /lote es distinto, como en el pipeline del II el lote sigue sin explicaciones y lo dice en error_ia.

Los reintentos son los del cliente del Proyecto II (2 reintentos solo en fallos transitorios). El timeout es nuevo: la llamada se hace en un hilo y si no contesta en TIMEOUT_IA segundos se deja de esperar y se devuelve 504.

Los fallos se pueden provocar sin red con el mock y la variable MOCK_FALLO (caido da 503, error da 502 y lento da 504). En PowerShell:

$env:MOCK_FALLO="caido"; python -m servicio.app

curl.exe -i -X POST http://127.0.0.1:8000/analyze -H "Content-Type: application/json" -d "@scripts/transaccion_alerta.json"

Sale un 503 con el request_id, /health pasa a degraded y en el log queda la causa con el mismo request_id. Para quitarlo, Remove-Item Env:MOCK_FALLO y volver a arrancar.

**Logs y monitorización**

Los logs salen por stdout (es lo que se ve en la pestaña Logs de Render) con el formato fecha nivel logger evento clave=valor, por ejemplo:

INFO servicio analyze_ok request_id=80c72acc5f8d probabilidad=0.9074 alerta=1 proveedor=mock latencia_ia_ms=0.4

Cada petición deja una línea con request_id, método, ruta, código y latencia_ms, y el request_id también va en la cabecera X-Request-ID y en los errores. Así se busca una petición en el log. No se loguean las cuentas, ni el token, ni el texto completo del prompt. Las peticiones que hace el dashboard cada 5 segundos van en DEBUG para no llenar el log.

Lo que se monitoriza (en /metricas y en el dashboard): peticiones por ruta, respuestas por código, latencia media y p95 de la API, llamadas al LLM con sus errores y su latencia media y p95, transacciones analizadas, alertas y porcentaje de alertas, alertas por lote (con el F1 si el csv trae la etiqueta) y etiquetas confirmadas. Todo está en memoria y se pierde al reiniciar.

**Historial de las cuentas**

Lo que más ayuda al modelo es saber si las cuentas ya han participado antes en blanqueo (ver el README del II). En el II ese historial quedaba fijo en el joblib. Ahora el analista confirma desde el dashboard (o con POST /etiquetas) si una alerta era blanqueo o no y el historial se actualiza al momento. Por ejemplo, una transacción ACH entre dos cuentas nuevas da 0,0017. Si se confirma que era blanqueo, la siguiente transacción de esa cuenta de origen da 0,708 y salta la alerta.

Las etiquetas se apuntan en salida/etiquetas.jsonl y se vuelven a cargar al arrancar. En Render el disco se borra en cada despliegue, así que allí solo duran mientras el servicio está encendido. Para guardarlas de verdad haría falta una base de datos.

**Variables de entorno**

Todas están en .env.example en la raíz del repo. Sin ninguna el servicio arranca en mock con los ficheros del Proyecto II.

PROVEEDOR_IA: mock (por defecto) o hf. Con hf hace falta HF_TOKEN y si no está el servicio no arranca.

HF_TOKEN y HF_MODEL: los del Proyecto II. El token nunca va en el repo.

TIMEOUT_IA: segundos que se espera al LLM (por defecto 20).

MOCK_FALLO: solo para provocar fallos con el mock (caido, error o lento).

LOG_LEVEL: INFO por defecto.

MODELO_PATH, MUESTRA_PATH y ETIQUETAS_PATH: para usar otros ficheros (opcionales).

**Despliegue en Render**

URL: https://dsia-aml-calderon.onrender.com (el dashboard está en la raíz y la API en las mismas rutas)

Como es el plan gratuito se duerme después de un rato sin uso y la primera petición puede tardar casi un minuto.

Último smoke en verde contra esa URL: https://github.com/adriancalderoncan/dsia-26-27-calderon-adrian/actions/runs/46287818918

Versión: 0.9.0-rc1

API y dashboard van en el mismo Web Service. Todo está en render.yaml en la raíz del repo (Blueprint), así que en Render basta con New → Blueprint → elegir el repo.

1. Build: pip install -r proyecto_iii/requirements.txt && cd proyecto_ii && python -m aml.pipeline --input data/muestra.csv --output-dir salida --explicar 0. El pipeline del II hace de comprobación, si el modelo o la muestra no valen termina con código distinto de 0, el deploy falla y sigue la versión anterior.

2. Variables de entorno: PYTHON_VERSION 3.12.10 (la CI también usa Python 3.12), PROVEEDOR_IA mock, LOG_LEVEL INFO y TIMEOUT_IA 20. HF_TOKEN está con sync false, Render lo pide en el dashboard y no va en el yaml. Solo hace falta si se pone PROVEEDOR_IA=hf.

3. Start: gunicorn --chdir proyecto_iii wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120. Un solo worker porque las métricas y el historial están en memoria y con dos cada uno tendría los suyos.

4. Health check: /health.

5. Smoke: bash proyecto_iii/scripts/smoke_test.sh https://dsia-aml-calderon.onrender.com (o el workflow smoke de GitHub Actions, que se lanza a mano desde la pestaña Actions con la URL).

6. Rollback: Render → Events → el deploy anterior que funcionaba → Rollback. Después arreglar main con git revert para que el siguiente push no vuelva a romperlo.

El plan gratuito se duerme a los 15 minutos sin tráfico y la primera petición tarda casi un minuto, por eso el smoke espera hasta 90 segundos. Hay que abrir la URL un rato antes de la presentación.

Ensayo de producción: lo he probado en Linux (Ubuntu en WSL con Python 3.12) con una copia limpia de proyecto_ii y proyecto_iii, instalando solo proyecto_iii/requirements.txt y lanzando el build y el start de arriba con PORT=10000 y sin .env. El build termina con 0, gunicorn arranca, el smoke da OK y el proceso ocupa unos 285 MB, que entra en los 512 MB del plan gratuito.

**Tests**

Desde la carpeta proyecto_iii:

pytest -q

pytest -q -m "not integration"

pytest --cov=servicio --cov-report=term-missing --cov-fail-under=60

83 tests y un 99% de cobertura. Usan un modelo pequeño que se entrena en un fixture con 120 transacciones (como en el II) y el cliente de test de Flask. Hay tests del contrato de /analyze, de las entradas que tienen que dar 400, de /health en ok y degraded (503 sin modelo), de /analyze/varias, del lote con la muestra y con un csv subido, de las etiquetas (incluido que se recuperan al reiniciar y que no se pueden repetir), de los fallos del LLM con MOCK_FALLO (502, 503 y 504), de un error inesperado (500 sin traza), de que el log no tiene las cuentas y de la configuración. El test marcado como integration usa el modelo y la muestra de verdad y comprueba que el lote da lo mismo que el pipeline del II (78 alertas, 74 de blanqueo). Nunca se llama a Hugging Face.

**CI**

En el workflow del repo (.github/workflows/ci.yml) hay un paso más para el Proyecto III que lanza pytest en proyecto_iii con cobertura de servicio y mínimo del 60%. Siempre con el mock, sin token. Además está .github/workflows/smoke.yml para pasar el smoke contra Render a mano.

**Limitaciones**

Las métricas, las alertas recientes y las etiquetas están en memoria (y las etiquetas en un fichero que en Render se borra). Con varios workers o varias máquinas haría falta una base de datos o Redis.

La API no tiene autenticación. Con el mock no pasa nada, pero con PROVEEDOR_IA=hf cualquiera podría gastar crédito de Hugging Face, así que en ese caso habría que añadir una clave.

El modelo no se reentrena solo con las etiquetas nuevas, solo se actualiza el historial. Para reentrenar hay que lanzar aml.train y reiniciar.

Mi cuenta de Hugging Face no tiene crédito (devuelve 402, ver el README del II), así que con PROVEEDOR_IA=hf las alertas dan 503 ia_no_disponible y los lotes salen sin explicaciones. Con crédito funcionaría sin tocar código.

**Uso de IA**

En este proyecto he usado como ayuda principalmente Nemotron de NVIDIA, y Claude Code como herramienta adicional. Para qué las he usado está en AI_USAGE.md. Los Proyectos I y II los hice sin IA.
