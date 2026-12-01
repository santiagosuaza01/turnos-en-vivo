"""Dobles de prueba compartidos."""

from __future__ import annotations

from datetime import datetime, timedelta

from turnos.domain import Prioridad, Turno

INICIO_JORNADA = datetime(2026, 12, 1, 8, 0, 0)


class RelojFalso:
    """Reloj controlable: cada lectura avanza un segundo.

    Así el orden de llegada de los turnos en las pruebas es determinista.
    """

    def __init__(self, inicio: datetime = INICIO_JORNADA, paso: timedelta = timedelta(seconds=1)) -> None:
        self.actual = inicio
        self._paso = paso

    def __call__(self) -> datetime:
        valor = self.actual
        self.actual += self._paso
        return valor

    def avanzar(self, delta: timedelta) -> None:
        self.actual += delta


def nuevo_turno(**cambios: object) -> Turno:
    """Turno general en espera, con valores por defecto sobreescribibles."""
    datos: dict[str, object] = {
        "codigo": "G-001",
        "tipo": "GENERAL",
        "secuencia": 1,
        "prioridad": Prioridad.NORMAL,
        "creado_en": INICIO_JORNADA,
    }
    datos.update(cambios)
    return Turno(**datos)  # type: ignore[arg-type]
