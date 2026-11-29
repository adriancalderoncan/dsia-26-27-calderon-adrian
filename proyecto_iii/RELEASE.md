**Release v0.9.0-rc1**

Release candidate del Proyecto III (23/11/2026). La presentación es el 30/11/2026.

**Qué incluye**

API con Flask (/health, /analyze, /analyze/varias, /lote, /etiquetas, /muestra, /metricas, /alertas y /logs) que usa el paquete aml del Proyecto II sin cambiarlo.

Dashboard web en la misma URL con el estado del servicio, los indicadores, la muestra con casillas para analizar varias transacciones a la vez, el análisis de una escrita a mano y de un lote, las alertas recientes con los botones para confirmar y el log.

Errores con código HTTP según el tipo (400, 404, 409, 502, 503, 504 y 500), request_id en logs y respuestas, timeout en las llamadas al LLM y fallos simulados con MOCK_FALLO.

Historial de las cuentas que se actualiza con las etiquetas del analista.

render.yaml, smoke test, workflow de smoke y paso nuevo en la CI con cobertura mínima del 60%.

**Problemas conocidos**

La cuenta de Hugging Face no tiene crédito (402), así que la demo se hace con el mock.

Métricas, alertas y etiquetas en memoria. En Render se pierden al reiniciar o redesplegar.

Sin autenticación en la API.

El plan gratuito de Render se duerme y la primera petición tarda casi un minuto.

En Windows no se puede probar gunicorn, el ensayo de producción se ha hecho en WSL.

**Guion de la demo (5-7 minutos)**

1. Problema (1 min). Blanqueo en transacciones bancarias, muy poco blanqueo (1 de cada 981) y muchas falsas alarmas con reglas. Dataset de IBM y modelo del Proyecto II (F1 0,334 y PR-AUC 0,301 en test).

2. Arquitectura (1 min). El flujo del README, desde el csv o el json hasta el dashboard, y que el núcleo del II se importa sin reescribirlo.

3. Dashboard (2 min). Abrir la URL de Render (despertarla antes). Enseñar el estado y las métricas. Sacar 10 transacciones de la muestra con mitad blanqueo y mitad no, marcar varias, analizarlas juntas y leer las explicaciones. Analizar el lote de la muestra (78 alertas, 74 de blanqueo) y ver cómo cambian las métricas.

4. Historial de las cuentas (1 min). Analizar una transacción ACH entre cuentas nuevas (no salta), confirmar que era blanqueo y analizar otra de la misma cuenta (salta la alerta).

5. Robustez (1 min). En local con MOCK_FALLO=caido, curl a /analyze con scripts/transaccion_alerta.json da 503 limpio con request_id, /health pasa a degraded y en el log se encuentra la petición por su request_id.

6. Calidad (30 s). Tests (83, 99% de cobertura), CI en verde y smoke contra la URL pública.

7. Cierre (30 s). Limitaciones y qué haría después (base de datos para etiquetas y métricas, reentrenar con las etiquetas nuevas, autenticación).

**Tag**

git tag -a v0.9.0-rc1 -m "Release candidate del Proyecto III"

git push origin v0.9.0-rc1
