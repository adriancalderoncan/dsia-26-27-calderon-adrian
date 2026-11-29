"""Proyecto III, servicio web (API y dashboard) para el detector de blanqueo del Proyecto II."""

import sys
from pathlib import Path

VERSION = "0.9.0-rc1"

# el paquete aml esta en proyecto_ii y lo uso tal cual, sin copiarlo
PROYECTO_II = Path(__file__).resolve().parents[2] / "proyecto_ii"
if str(PROYECTO_II) not in sys.path:
    sys.path.append(str(PROYECTO_II))
