"""Eventos que viajan del sujeto (casos de uso) a los observadores (Notificador)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from turnos.domain.cola import EstadoCola
from turnos.domain.turno import Turno


class TipoEvento(StrEnum):
    TURNO_SOLICITADO = "turno_solicitado"
    TURNO_LLAMADO = "turno_llamado"
    TURNO_ATENDIDO = "turno_atendido"
    TURNO_CANCELADO = "turno_cancelado"


@dataclass(frozen=True, slots=True)
class EventoTurno:
    """Qué pasó, a qué turno, y cómo quedó la cola después del cambio.

    Llevar la cola completa permite que cada pantalla se redibuje con un solo
    mensaje, sin tener que volver a consultar al servidor.
    """

    tipo: TipoEvento
    turno: Turno
    cola: EstadoCola
