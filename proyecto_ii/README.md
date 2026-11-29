**Proyecto II - Automatización e integración de servicios**

![CI](https://github.com/adriancalderoncan/dsia-26-27-calderon-adrian/actions/workflows/ci.yml/badge.svg)

Pipeline para detectar transacciones de blanqueo de dinero. Junta dos piezas:

1. Un modelo de scikit-learn que entreno yo con las transacciones de IBM y que da a cada transacción una probabilidad de ser blanqueo.

2. Un LLM del Hub de Hugging Face (por la Inference API) que explica en castellano por qué una alerta puede ser sospechosa, como haría un analista.

Es la base del Proyecto III, que usará el mismo repo, los mismos datos, el mismo modelo y el mismo cliente.

**Flujo**

datos (csv de IBM) → carga y limpieza (datos.py) → variables de la transacción y del historial de las cuentas (features.py) → modelo sklearn (modelo.py) → alertas → explicación con Hugging Face (hf_client.py) → predicciones.csv, metricas.json, explicaciones.jsonl y run.log

**Estructura**

aml/datos.py: carga el csv, renombra las columnas en castellano y quita las filas que no se pueden usar

aml/features.py: saca las variables del modelo y el historial de las cuentas

aml/modelo.py: crear, guardar, cargar y usar el modelo, elegir el umbral y calcular las métricas

aml/train.py: entrenamiento (CLI)

aml/hf_client.py: cliente de Hugging Face con modo mock (CLI para probarlo)

aml/pipeline.py: el pipeline completo con inferencia (CLI)

modelos/: el modelo entrenado con el historial de las cuentas (modelo.joblib, 9 MB) y su informe (metricas_modelo.json)

data/muestra.csv: 5000 transacciones para probar el pipeline

crear_muestra.py: script que crea la muestra a partir del fichero completo

tests/: los tests con pytest

docs/: el diagrama del flujo de datos (diagrama_flujo.pdf)

**Dominio y datos**

Detección de blanqueo de dinero (anti money laundering) en transacciones bancarias. Es un problema real de los bancos: hay millones de transacciones y muy pocas son de blanqueo, así que revisarlas a mano es imposible y los sistemas de reglas dan muchas falsas alarmas.

Dataset: IBM Transactions for Anti Money Laundering (AML), de Erik Altman y otros (IBM Research). https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml

Artículo: Realistic Synthetic Financial Transactions for Anti-Money Laundering Models, NeurIPS 2023 (https://arxiv.org/abs/2306.16424)

Licencia: Community Data License Agreement - Sharing 1.0. La muestra del repo mantiene la misma licencia.

Fecha de descarga: 11/11/2026 (versión 8 de Kaggle)

Uso solo HI-Small_Trans.csv: 5.078.345 transacciones del 1 al 18 de septiembre de 2022, de las que 5.177 son blanqueo (más o menos 1 de cada 981). Los datos son sintéticos porque los datos reales de bancos no se pueden publicar. La descripción completa del dataset y de las columnas está en proyecto_i/README.md.

El fichero completo no está en el repo (476 MB). Para entrenar hay que descargarlo de Kaggle y dejarlo en Datos/ibm_transactions/HI-Small_Trans.csv. La muestra se vuelve a crear desde la raíz del repo con:

python proyecto_ii/crear_muestra.py

**Instalación**

Desde la raíz del repositorio:

py -3.13 -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

Todos los comandos de abajo se lanzan desde la carpeta proyecto_ii (cd proyecto_ii).

**Entrenamiento del modelo**

python -m aml.train --input ../Datos/ibm_transactions/HI-Small_Trans.csv

Guarda modelos/modelo.joblib y modelos/metricas_modelo.json. Tarda unos dos minutos (el entrenamiento en sí, 1 minuto).

Cómo entrena:

1. Quita las transacciones de después del 10 de septiembre. El autor avisa en Kaggle de que esas son casi todas de blanqueo (son el final de operaciones que empezaron antes) y meterían ruido en la evaluación. Quedan 5.077.237.

2. Ordena por fecha y parte en 60% entrenamiento, 20% validación y 20% test, que es lo que recomiendan los autores. Así el modelo se evalúa con transacciones posteriores a las que ha visto, como pasaría en un banco.

3. Variables de la propia transacción: formato de pago, moneda de pago, moneda recibida, si cambia de moneda, si es el mismo banco, si es la misma cuenta, el importe en logaritmo y la hora.

4. Variables del historial de las dos cuentas (origen y destino): cuántas transacciones han hecho antes y en cuántas de blanqueo confirmado han participado antes. Solo se mira hacia atrás y solo se usan las etiquetas que el banco ya conocería en ese momento: para validar se usa el historial de entrenamiento y para el test el de entrenamiento y validación. Ese último historial es el que se guarda en el joblib junto al modelo y el que usa el pipeline.

5. Modelo: OneHotEncoder para las categóricas y HistGradientBoostingClassifier, todo en un Pipeline de sklearn. Hiperparámetros: 300 iteraciones, learning rate 0,05, mínimo 200 transacciones por hoja, regularización L2 de 1 y sin early stopping (ver las comparaciones de abajo).

6. Como solo hay un 0,1% de blanqueo el umbral de 0,5 no sirve. El umbral se elige con los datos de validación buscando el mejor F1 y se guarda junto al modelo.

Resultados en test (1.015.448 transacciones, 1.143 de blanqueo):

| Métrica | Valor |
| --- | --- |
| Precisión | 0,362 |
| Recall | 0,310 |
| F1 (clase blanqueo) | 0,334 |
| PR-AUC | 0,301 |
| Alertas | 978 |
| Blanqueo detectado | 354 de 1.143 |

El accuracy no lo pongo porque un modelo que diga siempre "no es blanqueo" acierta el 99,9% y no detecta nada (F1 = 0). Un modelo al azar tendría un PR-AUC de 0,001, así que el modelo es unas 300 veces mejor que el azar. De cada 100 alertas unas 36 son blanqueo de verdad y encuentra casi un tercio de todo el blanqueo. En los artículos sobre este dataset los modelos de grafos (GNN) sacan más o menos entre 0,3 y 0,6 de F1 en este fichero, así que estamos en la parte baja de lo que consiguen ellos pero con un modelo mucho más simple.

**Cómo he llegado a este modelo**

Primero probé varios modelos solo con las variables de la propia transacción (puntos 3 y 5). Elegí siempre con los datos de validación, no con test, para no hacer trampa con el test:

| Modelo (solo variables de la transacción) | PR-AUC validación | F1 validación | PR-AUC test | F1 test |
| --- | --- | --- | --- | --- |
| Regresión logística (class_weight balanced) | 0,016 | 0,042 | 0,015 | 0,039 |
| HistGradientBoosting por defecto (200 iteraciones) | 0,039 | 0,108 | 0,036 | 0,106 |
| HistGradientBoosting con class_weight balanced | 0,059 | 0,144 | 0,055 | 0,130 |
| HistGradientBoosting más profundo (127 hojas) | 0,043 | 0,113 | 0,038 | 0,101 |
| Random forest (200 árboles, profundidad 16) | 0,067 | 0,151 | 0,063 | 0,141 |
| HistGradientBoosting, mínimo 200 por hoja y L2 | 0,070 | 0,151 | 0,066 | 0,143 |
| El mismo sin early stopping | 0,077 | 0,167 | 0,067 | 0,151 |

Lo que más ayuda es no dejar que el modelo aprenda de muy pocos casos (mínimo 200 transacciones por hoja y regularización), porque con tan poco blanqueo se aprende el ruido. El early stopping de sklearn separa un 10% al azar para decidir cuándo parar y con tan pocos casos de blanqueo paraba demasiado pronto. La regresión logística sale mucho peor porque no puede combinar variables (por ejemplo ACH y a la vez importe alto).

Cambiar de modelo apenas mejoraba, el límite lo ponían las variables. Así que con el mejor modelo probé a añadir variables nuevas:

| Variables añadidas | PR-AUC test | F1 test | Precisión test |
| --- | --- | --- | --- |
| Ninguna (solo la transacción) | 0,067 | 0,151 | 0,147 |
| Más datos de la fila (importe redondo, céntimos, minuto, día de la semana) | 0,070 | 0,152 | 0,138 |
| Grafo del día (a cuántas cuentas envía y de cuántas recibe cada cuenta, ciclos de 2 y 3 cuentas, caminos A → C → B) | 0,059 | 0,127 | 0,123 |
| Datos de la fila y actividad de cada cuenta en el historial (cuántas transacciones, a cuántas cuentas distintas, importe medio) | 0,139 | 0,157 | 0,372 |
| Lo de la fila anterior y la tasa de blanqueo de cada banco | 0,079 | 0,107 | 0,268 |
| Transacciones previas y blanqueo previo de las dos cuentas (el elegido) | 0,301 | 0,334 | 0,362 |

Las variables de grafo (patrones como ciclos o reparto del dinero entre muchas cuentas) no han funcionado porque en este fichero muy pocas transacciones de blanqueo forman esos patrones dentro del mismo día (solo un 3% están en un ciclo de 2). La tasa por banco empeora porque el modelo se aprende los bancos de entrenamiento.

Lo que sí funciona es saber si la cuenta ya ha participado antes en blanqueo: casi la mitad del blanqueo de test pasa por una cuenta que ya había blanqueado antes, frente al 12% de las transacciones normales. Es algo que un banco tiene (las cuentas ya investigadas y denunciadas), pero hay que tener en cuenta dos cosas:

En un banco las etiquetas tardan en llegar (una investigación lleva semanas), así que en la realidad el historial iría algo más atrasado y el resultado sería algo peor.

Una cuenta nueva o que nunca ha blanqueado no tiene esa pista y el modelo depende solo del resto de variables.

Con las variables nuevas volví a probar los hiperparámetros (mínimo por hoja 50, 200 o 500, 300 o 500 iteraciones, 31 o 63 hojas) y todos daban un F1 en validación entre 0,377 y 0,384, así que dejé los mismos. Con los de por defecto de sklearn el F1 en test baja a 0,21.

**Pipeline con inferencia**

python -m aml.pipeline --input data/muestra.csv --output-dir salida

Opciones: --modelo (por defecto modelos/modelo.joblib), --proveedor mock o hf (por defecto mock), --modelo-hf para cambiar el modelo del Hub y --explicar para decir cuántas alertas se mandan al LLM (por defecto 5).

Deja en --output-dir:

predicciones.csv: cada transacción con su probabilidad y si salta la alerta

metricas.json: número de transacciones y alertas, y si el csv trae la columna Is Laundering también precisión, recall y F1

explicaciones.jsonl: una línea por alerta explicada (fila, probabilidad, latencia_ms, proveedor, modelo y texto)

run.log: el log de la ejecución (también sale por pantalla)

Si se vuelve a lanzar con la misma carpeta sobrescribe los ficheros. Si el csv no trae Is Laundering también funciona, solo que no se puede evaluar. Si la trae pero con algún valor que no es 0 o 1 se para con un error de entrada.

Códigos de salida: 0 todo bien, 1 no se puede cargar el modelo y 2 la entrada está mal (no existe el fichero o faltan columnas). Si falla Hugging Face el pipeline no se para, lo apunta en el log y sigue sin explicaciones.

Con la muestra salen 78 alertas, de las que 74 son blanqueo (precisión 0,95 y recall 0,37). La precisión es mucho mayor que en el test completo porque en la muestra hay un 4% de blanqueo en vez de un 0,1%, así que estas cifras solo sirven para ver que funciona, las buenas son las del test.

**Cliente de Hugging Face**

Tarea: chat completion (LLM) con InferenceClient.chat_completion.

Modelo del Hub: meta-llama/Llama-3.1-8B-Instruct. Se puede cambiar con --modelo-hf o con HF_MODEL en el .env.

Para qué: el modelo de sklearn solo da una probabilidad, y un analista necesita saber por qué la transacción es sospechosa. Al LLM se le manda el formato de pago, los importes, las monedas, la fecha, en cuántas transacciones de blanqueo habían participado antes las cuentas y la probabilidad, y devuelve tres frases explicando la alerta y qué revisaría. No se le mandan los números de cuenta.

El cliente devuelve siempre una Explicacion (proveedor, modelo y texto), así el resto del código no depende de la librería de Hugging Face.

Errores: si falta el token o Hugging Face devuelve 400, 401, 402 (cuenta sin crédito), 403 o 404 lanza HFClientError y no se reintenta. Si es un fallo que se puede arreglar solo (429, 5xx o timeout) lanza ErrorTransitorio y se reintenta 2 veces.

Proveedor mock: devuelve [mock] y el principio del prompt, sin token ni internet. Es el que se usa en los tests y en la CI.

Para usar Hugging Face de verdad hay que copiar .env.example a .env en la raíz del repo y poner el token en HF_TOKEN (https://huggingface.co/settings/tokens). El .env no se sube a GitHub. Prueba rápida:

python -m aml.hf_client --proveedor mock --prompt "Hola"

python -m aml.hf_client --proveedor hf --prompt "Explica que es el blanqueo de dinero en una frase"

python -m aml.pipeline --input data/muestra.csv --output-dir salida --proveedor hf --explicar 3

Lo he probado con mi token. El token es válido pero mi cuenta gratuita no tiene crédito para Inference Providers y Hugging Face devuelve 402, así que el cliente lanza HFClientError sin reintentar y el pipeline termina bien (código 0) con las predicciones y sin explicaciones. Con crédito en la cuenta funcionaría sin cambiar nada del código.

**Tests**

pytest -q

pytest -q -m "not integration"

pytest --cov=aml --cov-report=term-missing --cov-fail-under=60

Hay tests de todos los módulos. Los de datos, features, modelo y pipeline usan un csv pequeño de 120 transacciones creado en tmp_path y un modelo pequeño que se entrena en un fixture, así se prueba que se guarda, se carga con joblib y predice. Los de Hugging Face usan el mock y un cliente falso, sin red. El test marcado como integration lanza el pipeline con data/muestra.csv y el modelo de modelos/.

**CI**

El mismo workflow del repo (.github/workflows/ci.yml) tiene un paso para el Proyecto II que lanza pytest en proyecto_ii con cobertura de aml y mínimo del 60%. En la CI siempre se usa el mock, no hace falta ningún token.

En requirements.txt scikit-learn está fijado a la 1.9.1, que es la versión con la que se ha entrenado modelo.joblib. Si se cambia de versión hay que volver a entrenar.

**Qué se ampliará en el Proyecto III**

API con Flask o FastAPI con /health y un endpoint para predecir una transacción que use pipeline, modelo y hf_client tal cual.

Dashboard para ver las alertas, la probabilidad y la explicación del LLM.

Actualizar el historial de las cuentas con las etiquetas nuevas que vayan llegando y probar patrones de grafo de varios días (ciclos y cadenas más largas).

Despliegue y monitorización (latencia de las llamadas al LLM, número de alertas por lote).
