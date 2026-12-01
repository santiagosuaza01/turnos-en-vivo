"""Difusor de eventos: lista de observadores detrás del puerto ``Notificador``."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import override

from turnos.domain import EventoTurno, Notificador

_log = logging.getLogger(__name__)


class DifusorEventos(Notificador):
    """Sujeto del Observer con suscripción dinámica.

    Como también implementa ``Notificador``, los casos de uso no saben si hay
    uno o varios observadores (WebSocket, log, ...). Si un observador falla, el
    error se registra y los demás reciben el evento igual: una pantalla caída no
    debe deshacer un turno que ya se guardó.
    """

    def __init__(self, observadores: Iterable[Notificador] = ()) -> None:
        self._observadores: list[Notificador] = list(observadores)

    def suscribir(self, observador: Notificador) -> None:
        self._observadores.append(observador)

    def desuscribir(self, observador: Notificador) -> None:
        self._observadores.remove(observador)

    @override
    def notificar(self, evento: EventoTurno) -> None:
        for observador in list(self._observadores):
            try:
                observador.notificar(evento)
            except Exception:  # aislar fallos entre observadores es justamente el objetivo
                _log.exception("El observador %r falló al recibir %s", observador, evento.tipo)
