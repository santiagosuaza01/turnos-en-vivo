"""Traducción de objetos del dominio a JSON (diccionarios) para HTTP y WebSocket.

Vive en infraestructura porque el formato de transporte no es asunto del dominio.
"""

from __future__ import annotations

from typing import Any

from turnos.application import TicketEmitido
from turnos.domain import CreadorTurno, EstadoCola, EventoTurno, Turno

type Json = dict[str, Any]


def turno_a_dict(turno: Turno) -> Json:
    return {
        "id": turno.id,
        "codigo": turno.codigo,
        "tipo": turno.tipo,
        "prioridad": turno.prioridad,
        "estado": turno.estado.nombre,
        "puesto": turno.puesto,
        "creado_en": turno.creado_en.isoformat(timespec="seconds"),
        "actualizado_en": turno.actualizado_en.isoformat(timespec="seconds"),
    }


def ticket_a_dict(ticket: TicketEmitido) -> Json:
    return {**turno_a_dict(ticket.turno), "turnos_antes": ticket.turnos_antes}


def estado_cola_a_dict(estado: EstadoCola) -> Json:
    return {
        "estrategia": estado.estrategia,
        "en_espera": [turno_a_dict(t) for t in estado.en_espera],
        "en_atencion": [turno_a_dict(t) for t in estado.en_atencion],
    }


def evento_a_dict(evento: EventoTurno) -> Json:
    return {
        "evento": evento.tipo.value,
        "turno": turno_a_dict(evento.turno),
        "cola": estado_cola_a_dict(evento.cola),
    }


def mensaje_inicial(estado: EstadoCola) -> Json:
    """Primer mensaje que recibe una pantalla al conectarse."""
    return {"evento": "estado_inicial", "turno": None, "cola": estado_cola_a_dict(estado)}


def creador_a_dict(creador: CreadorTurno) -> Json:
    return {
        "tipo": creador.tipo,
        "prefijo": creador.prefijo,
        "etiqueta": creador.etiqueta,
        "descripcion": creador.descripcion,
    }
