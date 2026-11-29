"""API y dashboard del detector de blanqueo.

Uso en local (desde la carpeta proyecto_iii)
    python -m servicio.app

En producción (Render) se arranca con gunicorn y wsgi.py, ver el README.
"""

import json
import logging
import os
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import pandas as pd
from aml.datos import DatosError, cargar_transacciones
from aml.modelo import ModeloError, cargar_modelo
from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from . import VERSION, analisis, ia
from .config import Config, leer_config
from .entrada import a_json, clave, validar_transaccion, validar_varias
from .errores import EntradaInvalida, ErrorServicio, NoDisponible, YaConfirmada
from .monitor import LogsEnMemoria, Monitor

logger = logging.getLogger("servicio")

FORMATO_LOG = "%(asctime)s %(levelname)s %(name)s %(message)s"
LOGS = LogsEnMemoria()
MAX_FILAS_LOTE = 200_000
MAX_EXPLICAR = 10
MAX_SELECCION = 50
# rutas que el dashboard consulta cada pocos segundos, se loguean en DEBUG para no llenar el log
RUTAS_CONSULTA = {"/", "/health", "/metricas", "/alertas", "/logs", "/static/<path:filename>"}


def preparar_logs(nivel: str) -> None:
    """Log por stdout (lo que se ve en Render) y las ultimas lineas en memoria para el dashboard."""
    logging.basicConfig(level=logging.WARNING, format=FORMATO_LOG, stream=sys.stdout)
    LOGS.setFormatter(logging.Formatter(FORMATO_LOG))
    raiz = logging.getLogger()
    if LOGS not in raiz.handlers:
        raiz.addHandler(LOGS)
    for nombre in ["servicio", "aml"]:
        logging.getLogger(nombre).setLevel(nivel)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)


def leer_json_modelo(path: Path) -> dict | None:
    """Las metricas del entrenamiento del Proyecto II, si estan."""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def numero(valor, defecto: int, minimo: int, maximo: int) -> int:
    """Parametro entero de la peticion dentro de unos limites."""
    if valor is None or valor == "":
        return defecto
    try:
        n = int(valor)
    except (TypeError, ValueError):
        raise EntradaInvalida(f"{valor} no es un número entero") from None
    if not minimo <= n <= maximo:
        raise EntradaInvalida(f"El número tiene que estar entre {minimo} y {maximo}")
    return n


def crear_app(config: Config | None = None) -> Flask:
    config = config or leer_config()
    preparar_logs(config.log_level)
    app = Flask(__name__)
    # 20 MB como mucho para los csv que se suben
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    app.json.ensure_ascii = False

    monitor = Monitor(config.proveedor)
    lock = threading.Lock()

    guardado = None
    # transacciones ya etiquetadas por el analista, para no sumarlas dos veces al historial
    confirmadas = set()
    try:
        guardado = cargar_modelo(config.modelo_path)
        confirmadas = analisis.cargar_etiquetas(config.etiquetas_path, guardado["historial"])
        logger.info("modelo_cargado umbral=%s etiquetas_recuperadas=%d", guardado["umbral"], len(confirmadas))
    except ModeloError as e:
        logger.error("modelo_no_disponible causa=%s", e)

    muestra = None
    try:
        muestra = cargar_transacciones(config.muestra_path)
    except DatosError as e:
        logger.error("muestra_no_disponible causa=%s", e)

    metricas_modelo = leer_json_modelo(config.metricas_modelo_path)
    logger.info("servicio_arrancado version=%s proveedor=%s", VERSION, config.proveedor)

    def necesito_modelo() -> dict:
        if guardado is None:
            raise NoDisponible("no hay modelo cargado")
        return guardado

    @app.before_request
    def empezar():
        g.request_id = uuid.uuid4().hex[:12]
        g.inicio = time.perf_counter()

    @app.after_request
    def terminar(respuesta):
        latencia_ms = round((time.perf_counter() - g.inicio) * 1000, 1)
        ruta = request.url_rule.rule if request.url_rule else "otra"
        monitor.peticion(ruta, respuesta.status_code, latencia_ms)
        if respuesta.status_code >= 500:
            nivel = logging.ERROR
        elif respuesta.status_code >= 400:
            nivel = logging.WARNING
        elif ruta in RUTAS_CONSULTA:
            nivel = logging.DEBUG
        else:
            nivel = logging.INFO
        logger.log(nivel, "peticion request_id=%s metodo=%s ruta=%s status=%d latencia_ms=%.1f",
                   g.request_id, request.method, request.path, respuesta.status_code, latencia_ms)
        respuesta.headers["X-Request-ID"] = g.request_id
        return respuesta

    def respuesta_error(codigo_http: int, codigo: str, mensaje: str):
        cuerpo = {"error": {"codigo": codigo, "mensaje": mensaje, "request_id": g.get("request_id")}}
        return jsonify(cuerpo), codigo_http

    @app.errorhandler(ErrorServicio)
    def error_servicio(e: ErrorServicio):
        nivel = logging.WARNING if e.codigo_http < 500 else logging.ERROR
        logger.log(nivel, "peticion_fallida request_id=%s codigo=%s status=%d causa=%s",
                   g.get("request_id"), e.codigo, e.codigo_http, e.detalle)
        return respuesta_error(e.codigo_http, e.codigo, e.mensaje)

    @app.errorhandler(HTTPException)
    def error_http(e: HTTPException):
        codigo = (e.name or "error").lower().replace(" ", "_")
        return respuesta_error(e.code or 500, codigo, e.description or e.name)

    @app.errorhandler(Exception)
    def error_inesperado(e: Exception):
        # la traza solo va al log, al cliente un mensaje generico
        logger.exception("error_inesperado request_id=%s", g.get("request_id"))
        return respuesta_error(500, "error_interno", "Error interno")

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html", version=VERSION)

    @app.get("/health")
    def health():
        checks = {
            "modelo": "ok" if guardado is not None else "falta modelo.joblib",
            "muestra": "ok" if muestra is not None else "falta muestra.csv",
            "proveedor": monitor.estado_ia,
        }
        mal = any(valor.startswith(("falta", "fallando")) for valor in checks.values())
        # sin modelo o sin muestra el servicio no sirve y da 503, asi Render no da por bueno el deploy
        # si solo falla el LLM sigue en 200 porque las predicciones funcionan, y no se reinicia en bucle
        codigo = 503 if guardado is None or muestra is None else 200
        return jsonify({"status": "degraded" if mal else "ok", "checks": checks,
                        "version": VERSION, "proveedor": config.proveedor}), codigo

    @app.post("/analyze")
    def analizar_transaccion():
        datos = request.get_json(silent=True)
        transaccion = validar_transaccion(datos)
        explicar = datos.get("explicar", True)
        if not isinstance(explicar, bool):
            raise EntradaInvalida("El campo explicar tiene que ser true o false")
        modelo = necesito_modelo()
        with lock:
            fila = analisis.analizar(modelo, transaccion).iloc[0]
        monitor.analisis(1, int(fila["alerta"]))

        explicacion = None
        if fila["alerta"] and explicar:
            try:
                explicacion = ia.explicar_alerta(config.proveedor, fila, fila["probabilidad"], config.timeout_ia)
            except ErrorServicio as e:
                monitor.ia_fallo(e.codigo)
                raise
            monitor.ia_ok(explicacion["latencia_ms"])

        respuesta = analisis.fila_a_json(fila)
        respuesta.update({"request_id": g.request_id, "umbral": modelo["umbral"],
                          "explicacion": explicacion, "proveedor": config.proveedor, "version": VERSION})
        if fila["alerta"]:
            monitor.alerta({"origen": "analyze", **respuesta})
        logger.info("analyze_ok request_id=%s probabilidad=%.4f alerta=%d proveedor=%s latencia_ia_ms=%s",
                    g.request_id, fila["probabilidad"], fila["alerta"], config.proveedor,
                    explicacion["latencia_ms"] if explicacion else None)
        return jsonify(respuesta)

    def explicar_alertas(alertas: pd.DataFrame, top: list[dict], n: int) -> str | None:
        """Explica las n primeras alertas. Si la IA falla se para y devuelve el código del error."""
        for alerta, (_, fila) in zip(top[:n], alertas.iterrows()):
            try:
                alerta["explicacion"] = ia.explicar_alerta(config.proveedor, fila, fila["probabilidad"],
                                                           config.timeout_ia)
            except ErrorServicio as e:
                # el resto del analisis sigue valiendo aunque no haya explicaciones
                monitor.ia_fallo(e.codigo)
                logger.error("analisis_sin_explicaciones request_id=%s codigo=%s causa=%s",
                             g.request_id, e.codigo, e.detalle)
                return e.codigo
            monitor.ia_ok(alerta["explicacion"]["latencia_ms"])
        return None

    @app.post("/analyze/varias")
    def analizar_varias():
        datos = request.get_json(silent=True)
        if not isinstance(datos, dict) or not isinstance(datos.get("transacciones"), list):
            raise EntradaInvalida("El cuerpo tiene que llevar una lista transacciones")
        if not 1 <= len(datos["transacciones"]) <= MAX_SELECCION:
            raise EntradaInvalida(f"Hay que mandar entre 1 y {MAX_SELECCION} transacciones")
        n_explicar = numero(datos.get("explicar"), 3, 0, MAX_EXPLICAR)
        transacciones = validar_varias(datos["transacciones"])
        modelo = necesito_modelo()

        inicio = time.perf_counter()
        # juntas en un mismo analisis, asi las de la misma cuenta cuentan en el historial de las siguientes
        with lock:
            resultado = analisis.analizar(modelo, transacciones)
        resumen = analisis.resumen_lote(modelo, resultado)
        resultados = {i: analisis.fila_a_json(fila) for i, fila in resultado.iterrows()}
        alertas = resultado[resultado["alerta"] == 1].sort_values("probabilidad", ascending=False)
        top = [resultados[i] for i in alertas.index]
        error_ia = explicar_alertas(alertas, top, n_explicar)

        latencia_ms = round((time.perf_counter() - inicio) * 1000, 1)
        monitor.analisis(resumen["transacciones"], resumen["alertas"])
        f1 = resumen["evaluacion"]["f1"] if resumen["evaluacion"] else None
        monitor.lote({"origen": "selección", "transacciones": resumen["transacciones"],
                      "alertas": resumen["alertas"], "f1": f1, "latencia_ms": latencia_ms})
        for alerta in top[:10]:
            monitor.alerta({"origen": "selección", **alerta})
        logger.info("varias_ok request_id=%s transacciones=%d alertas=%d latencia_ms=%.1f",
                    g.request_id, resumen["transacciones"], resumen["alertas"], latencia_ms)
        return jsonify({"request_id": g.request_id, **resumen, "resultados": list(resultados.values()),
                        "error_ia": error_ia, "latencia_ms": latencia_ms, "proveedor": config.proveedor})

    @app.post("/lote")
    def analizar_lote():
        n_explicar = numero(request.values.get("explicar"), 3, 0, MAX_EXPLICAR)
        modelo = necesito_modelo()
        fichero = request.files.get("fichero")
        if fichero and fichero.filename:
            origen = fichero.filename
            transacciones = leer_csv_subido(fichero)
        elif muestra is not None:
            origen = "muestra.csv"
            transacciones = muestra
        else:
            raise NoDisponible("no hay muestra y no se ha subido ningun fichero")

        inicio = time.perf_counter()
        with lock:
            resultado = analisis.analizar(modelo, transacciones)
        resumen = analisis.resumen_lote(modelo, resultado)
        alertas = resultado[resultado["alerta"] == 1].sort_values("probabilidad", ascending=False).head(20)
        top = [analisis.fila_a_json(fila) for _, fila in alertas.iterrows()]

        error_ia = explicar_alertas(alertas, top, n_explicar)
        latencia_ms = round((time.perf_counter() - inicio) * 1000, 1)
        monitor.analisis(resumen["transacciones"], resumen["alertas"])
        f1 = resumen["evaluacion"]["f1"] if resumen["evaluacion"] else None
        monitor.lote({"origen": origen, "transacciones": resumen["transacciones"],
                      "alertas": resumen["alertas"], "f1": f1, "latencia_ms": latencia_ms})
        for alerta in top[:10]:
            monitor.alerta({"origen": "lote", **alerta})
        logger.info("lote_ok request_id=%s transacciones=%d alertas=%d explicadas=%d latencia_ms=%.1f",
                    g.request_id, resumen["transacciones"], resumen["alertas"],
                    sum("explicacion" in a for a in top), latencia_ms)
        return jsonify({"request_id": g.request_id, "origen": origen, **resumen, "alertas_top": top,
                        "error_ia": error_ia, "latencia_ms": latencia_ms, "proveedor": config.proveedor})

    @app.post("/etiquetas")
    def confirmar_etiqueta():
        datos = request.get_json(silent=True)
        transaccion, es_blanqueo = analisis.leer_etiqueta(datos)
        modelo = necesito_modelo()
        k = clave(a_json(transaccion.iloc[0]))
        with lock:
            # una transaccion se etiqueta una sola vez, si no el historial se inflaria con cada clic
            if k in confirmadas:
                raise YaConfirmada(f"request_id={g.request_id}")
            confirmadas.add(k)
            analisis.anadir_etiqueta(modelo["historial"], transaccion, es_blanqueo)
            analisis.guardar_etiqueta(config.etiquetas_path, {**a_json(transaccion.iloc[0]),
                                                               "es_blanqueo": int(es_blanqueo)})
            ahora = analisis.analizar(modelo, transaccion).iloc[0]
        monitor.etiqueta()
        logger.info("etiqueta_ok request_id=%s es_blanqueo=%d", g.request_id, es_blanqueo)
        return jsonify({"request_id": g.request_id, "es_blanqueo": int(es_blanqueo),
                        "previas_origen": int(ahora["previas_origen"]),
                        "previas_destino": int(ahora["previas_destino"]),
                        "blanqueo_previo_origen": int(ahora["blanqueo_previo_origen"]),
                        "blanqueo_previo_destino": int(ahora["blanqueo_previo_destino"])})

    @app.get("/muestra")
    def ver_muestra():
        if muestra is None:
            raise NoDisponible("no hay muestra")
        n = numero(request.args.get("n"), 10, 1, 50)
        filas = muestra
        if request.args.get("solo_blanqueo") == "1" and "es_blanqueo" in muestra.columns:
            filas = muestra[muestra["es_blanqueo"] == 1]
        elegidas = filas.sample(min(n, len(filas)))
        return jsonify({"transacciones": [a_json(fila) for _, fila in elegidas.iterrows()]})

    @app.get("/metricas")
    def metricas():
        resumen = monitor.resumen()
        resumen["version"] = VERSION
        resumen["modelo"] = None
        if guardado is not None:
            resumen["modelo"] = {
                "umbral": guardado["umbral"],
                "cuentas_historial": len(guardado["historial"]["transacciones"]),
                "cuentas_con_blanqueo": len(guardado["historial"]["blanqueo"]),
                "test": metricas_modelo.get("test") if metricas_modelo else None,
            }
        return jsonify(resumen)

    @app.get("/alertas")
    def alertas():
        lista = monitor.resumen_alertas()
        for alerta in lista:
            alerta["confirmada"] = clave(alerta) in confirmadas
        return jsonify({"alertas": lista})

    @app.get("/logs")
    def logs():
        n = numero(request.args.get("n"), 50, 1, 200)
        return jsonify({"lineas": LOGS.ultimas(n)})

    def leer_csv_subido(fichero) -> pd.DataFrame:
        """Guarda el csv subido en una carpeta temporal y lo carga con aml.datos del Proyecto II."""
        if not fichero.filename.lower().endswith(".csv"):
            raise EntradaInvalida("Solo se aceptan ficheros .csv")
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "lote.csv"
            fichero.save(ruta)
            try:
                transacciones = cargar_transacciones(ruta)
            except DatosError as e:
                raise EntradaInvalida(str(e).replace(str(ruta), fichero.filename)) from None
            except (pd.errors.ParserError, UnicodeDecodeError, ValueError):
                raise EntradaInvalida("No se puede leer el csv") from None
        if transacciones.empty:
            raise EntradaInvalida("El csv no tiene ninguna transacción válida")
        if len(transacciones) > MAX_FILAS_LOTE:
            raise EntradaInvalida(f"Como mucho {MAX_FILAS_LOTE} transacciones por lote")
        return transacciones

    return app


if __name__ == "__main__":
    # servidor de desarrollo de Flask, sin debug. En Render se usa gunicorn
    crear_app().run(host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
