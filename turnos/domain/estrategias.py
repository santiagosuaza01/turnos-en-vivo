"""Patrón STRATEGY: política de orden de la cola.

Problema que resuelve: el negocio puede querer atender estrictamente por orden
de llegada o dar prelación a los turnos preferenciales. En lugar de un
``if modo == ...`` dentro de la cola, la política se encapsula en un objeto
intercambiable que se inyecta en ``Cola``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import datetime
from typing import override

from turnos.domain.turno import Turno


def _clave_llegada(turno: Turno) -> tuple[datetime, int]:
    # El id desempata turnos creados en el mismo instante.
    return (turno.creado_en, turno.id or 0)


class EstrategiaOrden(ABC):
    """Decide en qué orden se atienden los turnos en espera."""

    @property
    @abstractmethod
    def nombre(self) -> str: ...

    @property
    @abstractmethod
    def descripcion(self) -> str: ...

    @abstractmethod
    def ordenar(self, turnos: Iterable[Turno]) -> list[Turno]:
        """Devuelve una lista nueva; el primero es el siguiente en ser llamado."""


class PorLlegada(EstrategiaOrden):
    """FIFO puro: el que llegó primero se atiende primero."""

    nombre = "por_llegada"
    descripcion = "Por orden de llegada"

    @override
    def ordenar(self, turnos: Iterable[Turno]) -> list[Turno]:
        return sorted(turnos, key=_clave_llegada)


class ConPrioridad(EstrategiaOrden):
    """Mayor prioridad primero (preferenciales); a igual prioridad, por llegada."""

    nombre = "con_prioridad"
    descripcion = "Preferenciales primero"

    @override
    def ordenar(self, turnos: Iterable[Turno]) -> list[Turno]:
        return sorted(turnos, key=lambda t: (-t.prioridad, *_clave_llegada(t)))
