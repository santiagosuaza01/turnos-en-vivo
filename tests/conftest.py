"""Configuración global de pytest."""

import os

# turnos/main.py crea la aplicación al importarse (para `uvicorn turnos.main:app`).
# En las pruebas esa instancia no debe crear ni tocar el archivo turnos.db real.
os.environ.setdefault("TURNOS_DB", ":memory:")
