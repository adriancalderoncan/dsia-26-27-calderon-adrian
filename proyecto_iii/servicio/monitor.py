"""Métricas del servicio y últimas líneas del log, guardadas en memoria para el dashboard.

Se pierden al reiniciar el proceso. Para algo más serio habría que mandarlas a Prometheus o similar.
"""

import logging
import threading
import time
from collections import Counter, deque
from datetime import datetime


def resumen_latencias(valores) -> dict:
    """Media y percentil 95 en milisegundos."""
    if not valores:
        return {"n": 0, "media_ms": None, "p95_ms": None}
    ordenados = sorted(valores)
    p95 = ordenados[min(len(ordenados) - 1, int(len(ordenados) * 0.95))]
    return {"n": len(ordenados), "media_ms": round(sum(ordenados) / len(ordenados), 1), "p95_ms": round(p95, 1)}


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Monitor:
    """Contadores y latencias. Lleva un lock porque gunicorn atiende con varios hilos."""

    def __init__(self, proveedor: str):
        self.lock = threading.Lock()
        self.inicio = time.time()
        self.proveedor = proveedor
        self.estado_ia = proveedor
        self.peticiones = Counter()
        self.codigos = Counter()
        self.latencias_api = deque(maxlen=500)
        self.latencias_ia = deque(maxlen=500)
        self.llamadas_ia = 0
        self.errores_ia = Counter()
        self.transacciones = 0
        self.alertas = 0
        self.etiquetas = 0
        self.lotes = deque(maxlen=20)
        self.ultimas_alertas = deque(maxlen=50)

    def peticion(self, ruta: str, codigo: int, latencia_ms: float) -> None:
        with self.lock:
            self.peticiones[ruta] += 1
            self.codigos[str(codigo)] += 1
            self.latencias_api.append(latencia_ms)

    def ia_ok(self, latencia_ms: float) -> None:
        with self.lock:
            self.llamadas_ia += 1
            self.latencias_ia.append(latencia_ms)
            self.estado_ia = self.proveedor

    def ia_fallo(self, codigo: str) -> None:
        with self.lock:
            self.llamadas_ia += 1
            self.errores_ia[codigo] += 1
            self.estado_ia = f"fallando: {codigo}"

    def analisis(self, transacciones: int, alertas: int) -> None:
        with self.lock:
            self.transacciones += transacciones
            self.alertas += alertas

    def lote(self, datos: dict) -> None:
        with self.lock:
            self.lotes.appendleft({"hora": ahora(), **datos})

    def alerta(self, datos: dict) -> None:
        with self.lock:
            self.ultimas_alertas.appendleft({"hora": ahora(), **datos})

    def etiqueta(self) -> None:
        with self.lock:
            self.etiquetas += 1

    def resumen_alertas(self) -> list[dict]:
        with self.lock:
            # copias para que quien las use no cambie las guardadas
            return [dict(alerta) for alerta in self.ultimas_alertas]

    def resumen(self) -> dict:
        with self.lock:
            return {
                "uptime_s": round(time.time() - self.inicio),
                "peticiones": dict(self.peticiones),
                "codigos_http": dict(self.codigos),
                "latencia_api": resumen_latencias(self.latencias_api),
                "ia": {
                    "proveedor": self.proveedor,
                    "estado": self.estado_ia,
                    "llamadas": self.llamadas_ia,
                    "errores": dict(self.errores_ia),
                    "latencia": resumen_latencias(self.latencias_ia),
                },
                "transacciones_analizadas": self.transacciones,
                "alertas": self.alertas,
                "tasa_alertas": round(self.alertas / self.transacciones, 4) if self.transacciones else None,
                "etiquetas_confirmadas": self.etiquetas,
                "lotes": list(self.lotes),
            }


class LogsEnMemoria(logging.Handler):
    """Guarda las últimas líneas del log para enseñarlas en el dashboard."""

    def __init__(self, maximo: int = 200):
        super().__init__()
        self.lineas = deque(maxlen=maximo)

    def emit(self, record: logging.LogRecord) -> None:
        self.lineas.append(self.format(record))

    def ultimas(self, n: int) -> list[str]:
        return list(self.lineas)[-n:]
