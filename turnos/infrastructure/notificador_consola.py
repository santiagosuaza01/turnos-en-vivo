"""Segundo observador: deja rastro de cada evento en el log del servidor."""

from __future__ import annotations

import logging
from typing import override

from turnos.domain import EventoTurno, Notificador


class NotificadorConsola(Notificador):
    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._log = logger or logging.getLogger("turnos.eventos")

    @override
    def notificar(self, evento: EventoTurno) -> None:
        turno = evento.turno
        self._log.info(
            "%-16s %s → %s%s | en espera: %d",
            evento.tipo.value,
            turno.codigo,
            turno.estado.nombre,
            f" ({turno.puesto})" if turno.puesto else "",
            len(evento.cola.en_espera),
        )
