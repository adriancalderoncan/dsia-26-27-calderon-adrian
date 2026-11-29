"""Cliente de borde para Hugging Face.

Lo uso para que un LLM del Hub explique en castellano por qué una transacción ha saltado como alerta.
En los tests y en la CI siempre se usa el proveedor mock, que no necesita token ni internet.

Uso (desde la carpeta proyecto_ii)
    python -m aml.hf_client --proveedor mock --prompt "Hola"
    python -m aml.hf_client --proveedor hf --prompt "Explica que es el blanqueo de dinero en una frase"
"""

import argparse
import os
import time
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

MODELO_HF = "meta-llama/Llama-3.1-8B-Instruct"
MAX_TOKENS = 200
MAX_REINTENTOS = 2
ESPERA_SEGUNDOS = 0.5
# segundos como mucho por llamada, sin esto se puede quedar esperando para siempre
TIMEOUT_HF = 30


@dataclass
class Explicacion:
    proveedor: str
    modelo: str | None
    texto: str


class HFClientError(RuntimeError):
    """Fallo que no merece la pena reintentar (falta el token, 401, sin credito, modelo que no existe...)."""


class ErrorTransitorio(HFClientError):
    """Fallo que si puede arreglarse solo (429, 5xx, timeout)."""


def explicar(proveedor: str, prompt: str, modelo: str | None = None) -> Explicacion:
    """Manda el prompt al proveedor y devuelve siempre una Explicacion."""
    proveedor = proveedor.lower().strip()
    if proveedor == "mock":
        return Explicacion(proveedor="mock", modelo=None, texto=f"[mock] {prompt[:150]}")

    if proveedor == "hf":
        token = os.getenv("HF_TOKEN")
        if not token:
            raise HFClientError("Falta HF_TOKEN en el entorno (copia .env.example a .env)")
        from huggingface_hub import InferenceClient

        elegido = modelo or os.getenv("HF_MODEL") or MODELO_HF
        cliente = InferenceClient(api_key=token, provider="auto", timeout=TIMEOUT_HF)
        try:
            respuesta = cliente.chat_completion(
                messages=[{"role": "user", "content": prompt}],
                model=elegido,
                max_tokens=MAX_TOKENS,
            )
        except Exception as e:
            codigo = getattr(getattr(e, "response", None), "status_code", None)
            # 402 es que la cuenta no tiene credito, reintentar no sirve de nada
            if codigo == 402:
                raise HFClientError("Hugging Face ha devuelto 402, la cuenta no tiene credito para Inference Providers") from e
            if codigo in (400, 401, 403, 404):
                raise HFClientError(f"Hugging Face ha devuelto {codigo}, revisa el token o el modelo") from e
            raise ErrorTransitorio(f"Fallo al llamar a Hugging Face {e}") from e
        texto = respuesta.choices[0].message.content or ""
        return Explicacion(proveedor="hf", modelo=elegido, texto=texto.strip())

    raise HFClientError(f"Proveedor no soportado: {proveedor}")


def explicar_con_reintentos(proveedor: str, prompt: str, modelo: str | None = None) -> Explicacion:
    """Igual que explicar pero reintenta los fallos transitorios."""
    for intento in range(MAX_REINTENTOS + 1):
        try:
            return explicar(proveedor, prompt, modelo)
        except ErrorTransitorio:
            if intento == MAX_REINTENTOS:
                raise
            time.sleep(ESPERA_SEGUNDOS)


def crear_prompt(transaccion: dict, probabilidad: float) -> str:
    """Prompt para que el LLM explique una alerta (sin cuentas para no mandar identificadores)."""
    return (
        "Eres analista de prevencion de blanqueo de capitales. Un modelo ha marcado esta transaccion "
        f"como sospechosa con una probabilidad de {probabilidad:.2f}.\n"
        f"Formato de pago {transaccion['formato_pago']}, "
        f"importe pagado {transaccion['importe_pagado']:.2f} {transaccion['moneda_pago']}, "
        f"importe recibido {transaccion['importe_recibido']:.2f} {transaccion['moneda_recibida']}, "
        f"fecha {transaccion['fecha']}.\n"
        "Transacciones de blanqueo en las que ya habia participado la cuenta de origen "
        f"{transaccion.get('blanqueo_previo_origen', 0):.0f} y la de destino "
        f"{transaccion.get('blanqueo_previo_destino', 0):.0f}.\n"
        "Explica en tres frases cortas en castellano por que puede ser sospechosa y que revisarias."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prueba el cliente de Hugging Face")
    parser.add_argument("--proveedor", default="mock", choices=["mock", "hf"])
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--modelo", default=None, help="id del modelo del Hub (owner/name)")
    args = parser.parse_args(argv)
    try:
        respuesta = explicar_con_reintentos(args.proveedor, args.prompt, args.modelo)
    except HFClientError as e:
        print(f"ERROR {e}")
        return 1
    print(f"[{respuesta.proveedor} {respuesta.modelo}]\n{respuesta.texto}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
