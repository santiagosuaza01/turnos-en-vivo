"""Adaptador de entrada: API HTTP + WebSocket con FastAPI.

Solo traduce HTTP/JSON a llamadas al Facade ``ServicioTurnos`` y de vuelta.
No contiene reglas de negocio.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from turnos.application import ServicioTurnos
from turnos.domain import (
    ColaVacia,
    DatoInvalido,
    ErrorDominio,
    TipoTurnoDesconocido,
    TransicionInvalida,
    TurnoNoEncontrado,
)
from turnos.infrastructure.serializadores import (
    Json,
    creador_a_dict,
    estado_cola_a_dict,
    mensaje_inicial,
    turno_a_dict,
)
from turnos.infrastructure.websocket_notificador import WebSocketNotificador

# Excepción de dominio -> código HTTP. Starlette elige el manejador de la clase
# más específica (recorre el MRO), así que no hace falta ningún if/elif.
CODIGOS_HTTP: dict[type[ErrorDominio], int] = {
    ErrorDominio: status.HTTP_400_BAD_REQUEST,
    DatoInvalido: status.HTTP_422_UNPROCESSABLE_CONTENT,
    TipoTurnoDesconocido: status.HTTP_422_UNPROCESSABLE_CONTENT,
    TurnoNoEncontrado: status.HTTP_404_NOT_FOUND,
    TransicionInvalida: status.HTTP_409_CONFLICT,
    ColaVacia: status.HTTP_409_CONFLICT,
}

PAGINAS: dict[str, str] = {
    "/": "index.html",
    "/kiosko": "kiosko.html",
    "/operador": "operador.html",
    "/pantalla": "pantalla.html",
}


class SolicitudTurno(BaseModel):
    tipo: str = Field(min_length=1, max_length=30, examples=["GENERAL"])


class SolicitudLlamado(BaseModel):
    puesto: str = Field(min_length=1, max_length=30, examples=["Silla 1"])


def crear_api(
    servicio: ServicioTurnos,
    notificador_ws: WebSocketNotificador,
    directorio_static: Path,
    al_cerrar: Callable[[], None] = lambda: None,
) -> FastAPI:
    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        await notificador_ws.iniciar()
        yield
        await notificador_ws.detener()
        al_cerrar()

    app = FastAPI(
        title="Turnos en vivo",
        version="1.0.0",
        description="Kiosko, panel de operador y pantalla pública con la cola en tiempo real.",
        lifespan=ciclo_de_vida,
    )
    app.state.notificador_ws = notificador_ws

    for clase, codigo in CODIGOS_HTTP.items():
        app.add_exception_handler(clase, _manejador_error(codigo))

    app.mount("/static", StaticFiles(directory=directorio_static), name="static")
    for ruta, archivo in PAGINAS.items():
        app.add_api_route(ruta, _pagina(directorio_static / archivo), methods=["GET"], include_in_schema=False)

    # ------------------------------------------------------------- REST
    @app.get("/api/tipos", summary="Tipos de turno disponibles")
    def listar_tipos() -> list[Json]:
        return [creador_a_dict(c) for c in servicio.tipos_disponibles()]

    @app.get("/api/cola", summary="Estado actual de la cola")
    def estado_cola() -> Json:
        return estado_cola_a_dict(servicio.estado_cola())

    @app.post("/api/turnos", status_code=status.HTTP_201_CREATED, summary="Solicitar turno (kiosko)")
    def solicitar_turno(solicitud: SolicitudTurno) -> Json:
        turno = servicio.solicitar_turno(solicitud.tipo)
        return {**turno_a_dict(turno), "turnos_antes": servicio.estado_cola().posicion_de(turno.id)}

    @app.post("/api/turnos/siguiente", summary="Llamar al siguiente turno (operador)")
    def llamar_siguiente(solicitud: SolicitudLlamado) -> Json:
        return turno_a_dict(servicio.llamar_siguiente(solicitud.puesto))

    @app.post("/api/turnos/{turno_id}/atender", summary="Marcar un turno llamado como atendido")
    def atender(turno_id: int) -> Json:
        return turno_a_dict(servicio.atender(turno_id))

    @app.post("/api/turnos/{turno_id}/cancelar", summary="Cancelar un turno en espera o llamado")
    def cancelar(turno_id: int) -> Json:
        return turno_a_dict(servicio.cancelar(turno_id))

    # -------------------------------------------------------- tiempo real
    @app.websocket("/ws")
    async def tiempo_real(websocket: WebSocket) -> None:
        await notificador_ws.conectar(websocket, lambda: mensaje_inicial(servicio.estado_cola()))
        try:
            while True:
                await websocket.receive_text()  # las pantallas no envían nada; esto detecta el cierre
        except WebSocketDisconnect:
            pass
        finally:
            notificador_ws.desconectar(websocket)

    return app


def _manejador_error(codigo: int) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    async def manejar(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse(status_code=codigo, content={"detail": str(error), "error": type(error).__name__})

    return manejar


def _pagina(archivo: Path) -> Callable[[], FileResponse]:
    def servir() -> FileResponse:
        return FileResponse(archivo, media_type="text/html")

    return servir
