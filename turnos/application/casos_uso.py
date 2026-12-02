"""Casos de uso: cada clase orquesta el dominio para cumplir una intención del usuario.

Solo dependen de los puertos (``TurnoRepository``, ``Notificador``) y de las
abstracciones del dominio; no saben si detrás hay SQLite, memoria, WebSocket o
un log.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, override

from turnos.domain import (
    Cola,
    CreadorTurno,
    EstadoCola,
    EstrategiaOrden,
    EventoTurno,
    Notificador,
    RegistroFabricas,
    TipoEvento,
    Turno,
    TurnoRepository,
)

type Reloj = Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class TicketEmitido:
    """Lo que recibe el kiosko: el turno y cuántos turnos hay antes que él.

    ``turnos_antes`` sale de la misma foto de la cola que se envía a las pantallas,
    así el número del ticket y lo que muestra la pantalla siempre coinciden.
    """

    turno: Turno
    turnos_antes: int | None


class ConsultarEstadoCola:
    """Arma la cola con los turnos activos y la estrategia configurada."""

    def __init__(self, *, repositorio: TurnoRepository, estrategia: EstrategiaOrden) -> None:
        self._repositorio = repositorio
        self._estrategia = estrategia

    def cola(self) -> Cola:
        return Cola(self._estrategia, self._repositorio.listar_activos())

    def ejecutar(self) -> EstadoCola:
        return self.cola().instantanea()


class ListarTiposDeTurno:
    """Tipos de turno disponibles. El kiosko dibuja sus botones a partir de esta lista."""

    def __init__(self, *, fabricas: RegistroFabricas) -> None:
        self._fabricas = fabricas

    def ejecutar(self) -> list[CreadorTurno]:
        return self._fabricas.creadores()


class CasoDeUsoQueNotifica:
    """Base de los casos de uso que modifican turnos.

    Es el *sujeto* del patrón Observer: después de persistir cada cambio
    publica un ``EventoTurno`` con la cola actualizada.
    """

    def __init__(
        self,
        *,
        repositorio: TurnoRepository,
        consulta: ConsultarEstadoCola,
        notificador: Notificador,
        reloj: Reloj,
    ) -> None:
        self._repositorio = repositorio
        self._consulta = consulta
        self._notificador = notificador
        self._reloj = reloj

    def _guardar_y_notificar(self, turno: Turno, tipo: TipoEvento) -> EventoTurno:
        evento = EventoTurno(tipo, self._repositorio.guardar(turno), self._consulta.ejecutar())
        self._notificador.notificar(evento)
        return evento


class SolicitarTurno(CasoDeUsoQueNotifica):
    """El kiosko pide un turno de cierto tipo."""

    def __init__(
        self,
        *,
        repositorio: TurnoRepository,
        consulta: ConsultarEstadoCola,
        notificador: Notificador,
        reloj: Reloj,
        fabricas: RegistroFabricas,
    ) -> None:
        super().__init__(repositorio=repositorio, consulta=consulta, notificador=notificador, reloj=reloj)
        self._fabricas = fabricas

    def ejecutar(self, tipo: str) -> TicketEmitido:
        creador = self._fabricas.obtener(tipo)  # Factory Method elegido por registro, sin if/elif
        ahora = self._reloj()
        secuencia = self._repositorio.siguiente_secuencia(creador.tipo, ahora.date())
        evento = self._guardar_y_notificar(creador.emitir(secuencia, ahora), TipoEvento.TURNO_SOLICITADO)
        return TicketEmitido(evento.turno, evento.cola.posicion_de(evento.turno.id))


class LlamarSiguiente(CasoDeUsoQueNotifica):
    """El operador llama al siguiente turno según la estrategia de la cola."""

    def ejecutar(self, puesto: str) -> Turno:
        turno = self._consulta.cola().siguiente()
        turno.llamar(puesto, self._reloj())
        return self._guardar_y_notificar(turno, TipoEvento.TURNO_LLAMADO).turno


class TransicionDeTurno(CasoDeUsoQueNotifica, ABC):
    """Template Method: buscar el turno → aplicar la transición → guardar → notificar.

    Las subclases solo dicen *qué* transición aplicar y *qué* evento publicar.
    Si la transición no es válida, el estado del turno lanza ``TransicionInvalida``
    y no se guarda ni se notifica nada.
    """

    evento: ClassVar[TipoEvento]

    def ejecutar(self, turno_id: int) -> Turno:
        turno = self._repositorio.obtener(turno_id)
        self._aplicar(turno, self._reloj())
        return self._guardar_y_notificar(turno, self.evento).turno

    @abstractmethod
    def _aplicar(self, turno: Turno, ahora: datetime) -> None: ...


class AtenderTurno(TransicionDeTurno):
    evento = TipoEvento.TURNO_ATENDIDO

    @override
    def _aplicar(self, turno: Turno, ahora: datetime) -> None:
        turno.atender(ahora)


class CancelarTurno(TransicionDeTurno):
    evento = TipoEvento.TURNO_CANCELADO

    @override
    def _aplicar(self, turno: Turno, ahora: datetime) -> None:
        turno.cancelar(ahora)
