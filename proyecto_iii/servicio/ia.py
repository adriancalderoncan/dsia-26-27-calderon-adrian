"""Borde de la IA. Usa el cliente de Hugging Face del Proyecto II y le añade un timeout.

Traduce los errores del cliente a los del servicio
    HFClientError (sin token, 401, 402 sin credito...)  503 ia_no_disponible
    ErrorTransitorio despues de los reintentos           502 ia_error
    no responde antes de TIMEOUT_IA                      504 ia_timeout

Con el proveedor mock se pueden provocar estos fallos con la variable MOCK_FALLO (caido, error o lento).
"""

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturoTimeout

from aml.hf_client import ErrorTransitorio, HFClientError, crear_prompt, explicar_con_reintentos

from .errores import IAError, IANoDisponible, IATimeout

logger = logging.getLogger("servicio.ia")

# hilos para poder dejar de esperar al proveedor cuando pasa el timeout
HILOS = ThreadPoolExecutor(max_workers=4)


def llamar(proveedor: str, prompt: str, fallo: str, espera: float):
    """La llamada de verdad al cliente del Proyecto II, con los fallos simulados del mock."""
    if proveedor == "mock" and fallo == "caido":
        raise HFClientError("fallo simulado, el proveedor no esta disponible")
    if proveedor == "mock" and fallo == "error":
        raise ErrorTransitorio("fallo simulado, respuesta mala del proveedor")
    if proveedor == "mock" and fallo == "lento":
        time.sleep(espera)
    return explicar_con_reintentos(proveedor, prompt)


def explicar_alerta(proveedor: str, transaccion, probabilidad: float, timeout: float) -> dict:
    """Pide al LLM la explicación de una alerta y devuelve el texto con la latencia."""
    fallo = os.getenv("MOCK_FALLO", "").lower().strip()
    prompt = crear_prompt(transaccion, probabilidad)
    inicio = time.perf_counter()
    futuro = HILOS.submit(llamar, proveedor, prompt, fallo, timeout + 0.5)
    try:
        respuesta = futuro.result(timeout=timeout)
    except FuturoTimeout:
        raise IATimeout(f"proveedor={proveedor} sin respuesta en {timeout} s") from None
    except ErrorTransitorio as e:
        raise IAError(f"proveedor={proveedor} {e}") from e
    except HFClientError as e:
        raise IANoDisponible(f"proveedor={proveedor} {e}") from e
    latencia_ms = round((time.perf_counter() - inicio) * 1000, 1)
    return {"proveedor": respuesta.proveedor, "modelo": respuesta.modelo,
            "texto": respuesta.texto, "latencia_ms": latencia_ms}
