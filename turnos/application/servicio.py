"""Patrón FACADE: ServicioTurnos.

Problema que resuelve: los adaptadores de entrada (la API HTTP y el
WebSocket) necesitarían conocer y coordinar seis casos de uso, la cola, la
estrategia y las fábricas. El Facade les ofrece una interfaz pequeña con
operaciones del negocio y esconde todo ese subsistema.

Además serializa las operaciones con un candado: el servidor atiende
peticiones en varios hilos y dos kioskos que piden turno al mismo tiempo no
deben recibir el mismo número.
"""

from __future__ import annotations

import threading

from turnos.application.casos_uso import (
    AtenderTurno,
    CancelarTurno,
    ConsultarEstadoCola,
    LlamarSiguiente,
    ListarTiposDeTurno,
    SolicitarTurno,
    TicketEmitido,
)
from turnos.domain import CreadorTurno, EstadoCola, Turno


class ServicioTurnos:
    def __init__(
        self,
        *,
        solicitar: SolicitarTurno,
        llamar_siguiente: LlamarSiguiente,
        atender: AtenderTurno,
        cancelar: CancelarTurno,
        consultar: ConsultarEstadoCola,
        listar_tipos: ListarTiposDeTurno,
    ) -> None:
        self._solicitar = solicitar
        self._llamar_siguiente = llamar_siguiente
        self._atender = atender
        self._cancelar = cancelar
        self._consultar = consultar
        self._listar_tipos = listar_tipos
        self._candado = threading.RLock()

    def solicitar_turno(self, tipo: str) -> TicketEmitido:
        with self._candado:
            return self._solicitar.ejecutar(tipo)

    def llamar_siguiente(self, puesto: str) -> Turno:
        with self._candado:
            return self._llamar_siguiente.ejecutar(puesto)

    def atender(self, turno_id: int) -> Turno:
        with self._candado:
            return self._atender.ejecutar(turno_id)

    def cancelar(self, turno_id: int) -> Turno:
        with self._candado:
            return self._cancelar.ejecutar(turno_id)

    def estado_cola(self) -> EstadoCola:
        with self._candado:
            return self._consultar.ejecutar()

    def tipos_disponibles(self) -> list[CreadorTurno]:
        return self._listar_tipos.ejecutar()
