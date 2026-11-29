"""Configuración del servicio, sale toda de variables de entorno."""

import os
from dataclasses import dataclass
from pathlib import Path

from . import PROYECTO_II

PROYECTO_III = Path(__file__).resolve().parents[1]


@dataclass
class Config:
    proveedor: str = "mock"
    modelo_path: Path = PROYECTO_II / "modelos" / "modelo.joblib"
    metricas_modelo_path: Path = PROYECTO_II / "modelos" / "metricas_modelo.json"
    muestra_path: Path = PROYECTO_II / "data" / "muestra.csv"
    etiquetas_path: Path = PROYECTO_III / "salida" / "etiquetas.jsonl"
    timeout_ia: float = 20.0
    log_level: str = "INFO"


def leer_config() -> Config:
    """Lee las variables de entorno. Si no hay ninguna se arranca en mock con los ficheros del Proyecto II."""
    base = Config()
    # con or tambien se usa el valor por defecto si la variable esta vacia en el .env
    config = Config(
        proveedor=(os.getenv("PROVEEDOR_IA") or base.proveedor).lower().strip(),
        modelo_path=Path(os.getenv("MODELO_PATH") or base.modelo_path),
        metricas_modelo_path=Path(os.getenv("METRICAS_MODELO_PATH") or base.metricas_modelo_path),
        muestra_path=Path(os.getenv("MUESTRA_PATH") or base.muestra_path),
        etiquetas_path=Path(os.getenv("ETIQUETAS_PATH") or base.etiquetas_path),
        timeout_ia=float(os.getenv("TIMEOUT_IA") or base.timeout_ia),
        log_level=(os.getenv("LOG_LEVEL") or base.log_level).upper(),
    )
    comprobar_config(config)
    return config


def comprobar_config(config: Config) -> None:
    """Falla al arrancar y no en la primera peticion si falta algo obligatorio."""
    if config.proveedor not in ("mock", "hf"):
        raise RuntimeError(f"PROVEEDOR_IA tiene que ser mock o hf, no {config.proveedor}")
    if config.proveedor == "hf" and not os.getenv("HF_TOKEN"):
        raise RuntimeError("PROVEEDOR_IA=hf necesita HF_TOKEN")
    if config.timeout_ia <= 0:
        raise RuntimeError("TIMEOUT_IA tiene que ser mayor que 0")
    if config.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise RuntimeError(f"LOG_LEVEL tiene que ser DEBUG, INFO, WARNING o ERROR, no {config.log_level}")
