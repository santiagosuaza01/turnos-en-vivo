"""COMPOSITION ROOT: aquí y solo aquí se conectan las dependencias.

Cada capa recibe sus colaboradores ya construidos; ninguna crea los suyos.
Para cambiar SQLite por otra base de datos, la estrategia de orden o agregar
un tipo de turno, el único archivo que se toca es este.

Ejecutar:  uvicorn turnos.main:app --reload

Variables de entorno opcionales:
    TURNOS_DB          ruta del archivo SQLite (por defecto: turnos.db)
    TURNOS_ESTRATEGIA  "prioridad" (por defecto) o "llegada"
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI

from turnos.application import (
    AtenderTurno,
    CancelarTurno,
    ConsultarEstadoCola,
    DifusorEventos,
    LlamarSiguiente,
    ListarTiposDeTurno,
    ServicioTurnos,
    SolicitarTurno,
)
from turnos.domain import (
    ConPrioridad,
    CreadorTurnoCita,
    CreadorTurnoGeneral,
    CreadorTurnoPreferencial,
    EstrategiaOrden,
    PorLlegada,
    RegistroFabricas,
)
from turnos.infrastructure.api import crear_api
from turnos.infrastructure.notificador_consola import NotificadorConsola
from turnos.infrastructure.sqlite_repositorio import SQLiteTurnoRepository
from turnos.infrastructure.websocket_notificador import WebSocketNotificador

DIRECTORIO_STATIC = Path(__file__).resolve().parent.parent / "static"

ESTRATEGIAS: dict[str, type[EstrategiaOrden]] = {
    "prioridad": ConPrioridad,
    "llegada": PorLlegada,
}


def crear_estrategia(nombre: str) -> EstrategiaOrden:
    try:
        return ESTRATEGIAS[nombre.strip().lower()]()
    except KeyError:
        raise ValueError(f"Estrategia '{nombre}' desconocida. Opciones: {', '.join(ESTRATEGIAS)}") from None


def crear_aplicacion(ruta_db: str | None = None, estrategia: str | None = None) -> FastAPI:
    ruta_db = ruta_db or os.environ.get("TURNOS_DB", "turnos.db")
    orden = crear_estrategia(estrategia or os.environ.get("TURNOS_ESTRATEGIA", "prioridad"))

    # Adaptadores de salida: implementan los puertos del dominio.
    repositorio = SQLiteTurnoRepository(ruta_db)
    notificador_ws = WebSocketNotificador()
    notificador = DifusorEventos([notificador_ws, NotificadorConsola()])  # Observer: dos observadores

    # Tipos de turno disponibles: para agregar uno nuevo basta con registrar su fábrica aquí.
    fabricas = RegistroFabricas([CreadorTurnoGeneral(), CreadorTurnoPreferencial(), CreadorTurnoCita()])

    # Casos de uso.
    consulta = ConsultarEstadoCola(repositorio=repositorio, estrategia=orden)
    comunes = {"repositorio": repositorio, "consulta": consulta, "notificador": notificador, "reloj": datetime.now}
    servicio = ServicioTurnos(
        solicitar=SolicitarTurno(fabricas=fabricas, **comunes),
        llamar_siguiente=LlamarSiguiente(**comunes),
        atender=AtenderTurno(**comunes),
        cancelar=CancelarTurno(**comunes),
        consultar=consulta,
        listar_tipos=ListarTiposDeTurno(fabricas=fabricas),
    )

    # Adaptador de entrada: HTTP + WebSocket.
    return crear_api(servicio, notificador_ws, DIRECTORIO_STATIC, al_cerrar=repositorio.cerrar)


def _configurar_log() -> None:
    log = logging.getLogger("turnos")
    if not log.handlers:
        manejador = logging.StreamHandler()
        manejador.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))
        log.addHandler(manejador)
        log.setLevel(logging.INFO)


_configurar_log()
app = crear_aplicacion()
