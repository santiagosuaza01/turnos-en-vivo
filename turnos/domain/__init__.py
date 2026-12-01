"""Capa de dominio: entidades, patrones y puertos. Solo librería estándar."""

from turnos.domain.cola import Cola, EstadoCola
from turnos.domain.estados import (
    Atendido,
    Cancelado,
    Esperando,
    EstadoTurno,
    Llamado,
    estado_desde_nombre,
    nombres_estados_activos,
)
from turnos.domain.estrategias import ConPrioridad, EstrategiaOrden, PorLlegada
from turnos.domain.eventos import EventoTurno, TipoEvento
from turnos.domain.excepciones import (
    ColaVacia,
    DatoInvalido,
    ErrorDominio,
    EstadoDesconocido,
    TipoTurnoDesconocido,
    TipoTurnoDuplicado,
    TransicionInvalida,
    TurnoNoEncontrado,
)
from turnos.domain.fabricas import (
    CreadorTurno,
    CreadorTurnoCita,
    CreadorTurnoGeneral,
    CreadorTurnoPreferencial,
    RegistroFabricas,
)
from turnos.domain.puertos import Notificador, TurnoRepository
from turnos.domain.turno import Prioridad, Turno

__all__ = [
    "Atendido",
    "Cancelado",
    "Cola",
    "ColaVacia",
    "ConPrioridad",
    "CreadorTurno",
    "CreadorTurnoCita",
    "CreadorTurnoGeneral",
    "CreadorTurnoPreferencial",
    "DatoInvalido",
    "ErrorDominio",
    "Esperando",
    "EstadoCola",
    "EstadoDesconocido",
    "EstadoTurno",
    "EstrategiaOrden",
    "EventoTurno",
    "Llamado",
    "Notificador",
    "PorLlegada",
    "Prioridad",
    "RegistroFabricas",
    "TipoEvento",
    "TipoTurnoDesconocido",
    "TipoTurnoDuplicado",
    "TransicionInvalida",
    "Turno",
    "TurnoNoEncontrado",
    "TurnoRepository",
    "estado_desde_nombre",
    "nombres_estados_activos",
]
