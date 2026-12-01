"""Patrón STATE: ciclo de vida de un turno.

Problema que resuelve: un turno se comporta distinto según su estado (un turno
atendido no se puede volver a llamar, uno en espera no se puede "atender"...).
Sin State, esa lógica termina en cadenas de ``if estado == ...`` repetidas en
cada operación. Aquí cada estado es una clase que sabe qué transiciones admite;
el ``Turno`` simplemente delega en su estado actual.

Transiciones válidas::

    Esperando ──llamar──▶ Llamado ──atender──▶ Atendido
        │                    │
        └──cancelar──▶ Cancelado ◀──cancelar──┘

Cualquier otra transición lanza ``TransicionInvalida``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import TYPE_CHECKING, ClassVar, override

from turnos.domain.excepciones import EstadoDesconocido, TransicionInvalida

if TYPE_CHECKING:
    from turnos.domain.turno import Turno


class EstadoTurno(ABC):
    """Estado abstracto.

    Por defecto *toda* transición es inválida; cada estado concreto sobrescribe
    únicamente las que permite. Así el diagrama de estados queda escrito en un
    solo lugar y agregar un estado nuevo no obliga a tocar los existentes.
    """

    # Banderas que cada estado responde por sí mismo (polimorfismo en lugar de
    # preguntar "¿cuál es tu estado?" desde fuera).
    en_espera: ClassVar[bool] = False
    en_atencion: ClassVar[bool] = False
    es_final: ClassVar[bool] = False

    @property
    @abstractmethod
    def nombre(self) -> str:
        """Nombre estable del estado; se usa para persistirlo."""

    def llamar(self, turno: Turno, puesto: str, ahora: datetime) -> None:
        raise TransicionInvalida(self.nombre, "llamar")

    def atender(self, turno: Turno, ahora: datetime) -> None:
        raise TransicionInvalida(self.nombre, "atender")

    def cancelar(self, turno: Turno, ahora: datetime) -> None:
        raise TransicionInvalida(self.nombre, "cancelar")

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"


class Esperando(EstadoTurno):
    """El cliente tiene su ticket y está en la cola."""

    nombre = "ESPERANDO"
    en_espera = True

    @override
    def llamar(self, turno: Turno, puesto: str, ahora: datetime) -> None:
        turno._asignar_puesto(puesto)
        turno._cambiar_estado(Llamado(), ahora)

    @override
    def cancelar(self, turno: Turno, ahora: datetime) -> None:
        turno._cambiar_estado(Cancelado(), ahora)


class Llamado(EstadoTurno):
    """Un operador llamó el turno a su puesto; el cliente está siendo atendido."""

    nombre = "LLAMADO"
    en_atencion = True

    @override
    def atender(self, turno: Turno, ahora: datetime) -> None:
        turno._cambiar_estado(Atendido(), ahora)

    @override
    def cancelar(self, turno: Turno, ahora: datetime) -> None:
        turno._cambiar_estado(Cancelado(), ahora)


class Atendido(EstadoTurno):
    """Estado final: el servicio se completó."""

    nombre = "ATENDIDO"
    es_final = True


class Cancelado(EstadoTurno):
    """Estado final: el turno se anuló (el cliente se fue o no se presentó)."""

    nombre = "CANCELADO"
    es_final = True


_ESTADOS: dict[str, type[EstadoTurno]] = {
    clase.nombre: clase for clase in (Esperando, Llamado, Atendido, Cancelado)
}


def estado_desde_nombre(nombre: str) -> EstadoTurno:
    """Reconstruye un estado a partir de su nombre persistido (búsqueda en tabla, sin if/elif)."""
    try:
        return _ESTADOS[nombre]()
    except KeyError:
        raise EstadoDesconocido(nombre) from None


def nombres_estados_activos() -> tuple[str, ...]:
    """Nombres de los estados no finales (los que todavía cuentan en la cola)."""
    return tuple(nombre for nombre, clase in _ESTADOS.items() if not clase.es_final)
