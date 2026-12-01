"""La cola de turnos y su instantánea inmutable."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from turnos.domain.estrategias import EstrategiaOrden
from turnos.domain.excepciones import ColaVacia
from turnos.domain.turno import Turno


@dataclass(frozen=True, slots=True)
class EstadoCola:
    """Foto de la cola en un instante; es lo que ven las pantallas."""

    en_espera: tuple[Turno, ...]
    en_atencion: tuple[Turno, ...]
    estrategia: str

    def posicion_de(self, turno_id: int | None) -> int | None:
        """Cuántos turnos hay antes del indicado (0 = es el siguiente)."""
        return next(
            (indice for indice, turno in enumerate(self.en_espera) if turno.id == turno_id),
            None,
        )


class Cola:
    """Agrupa los turnos activos y delega el orden en una ``EstrategiaOrden``.

    La estrategia llega por el constructor (inyección de dependencias), así que
    la cola no sabe ni le importa qué política concreta se está usando.
    """

    def __init__(self, estrategia: EstrategiaOrden, turnos: Iterable[Turno] = ()) -> None:
        self._estrategia = estrategia
        self._turnos: list[Turno] = list(turnos)

    @property
    def estrategia(self) -> EstrategiaOrden:
        return self._estrategia

    def agregar(self, turno: Turno) -> None:
        self._turnos.append(turno)

    def en_espera(self) -> list[Turno]:
        return self._estrategia.ordenar(t for t in self._turnos if t.en_espera)

    def en_atencion(self) -> list[Turno]:
        """Turnos llamados, el más reciente primero."""
        return sorted(
            (t for t in self._turnos if t.en_atencion),
            key=lambda t: t.actualizado_en,
            reverse=True,
        )

    def siguiente(self) -> Turno:
        pendientes = self.en_espera()
        if not pendientes:
            raise ColaVacia()
        return pendientes[0]

    def instantanea(self) -> EstadoCola:
        return EstadoCola(
            en_espera=tuple(self.en_espera()),
            en_atencion=tuple(self.en_atencion()),
            estrategia=self._estrategia.descripcion,
        )

    def __len__(self) -> int:
        return len(self.en_espera())
