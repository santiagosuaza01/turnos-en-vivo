"""Adaptador OBSERVER: difunde cada evento a todos los navegadores conectados por WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Protocol, override

from turnos.domain import EventoTurno, Notificador
from turnos.infrastructure.serializadores import Json, evento_a_dict

type Trabajo = Callable[[], Awaitable[None]]


class ConexionWebSocket(Protocol):
    """Lo mínimo que se necesita de un WebSocket (``fastapi.WebSocket`` lo cumple)."""

    async def accept(self) -> None: ...

    async def send_json(self, data: Json) -> None: ...


class WebSocketNotificador(Notificador):
    """Observador concreto: cada ``EventoTurno`` se envía a todas las pantallas.

    Puente entre dos mundos: los casos de uso son síncronos y corren en hilos
    del servidor, mientras que los WebSocket viven en el event loop de asyncio.
    ``notificar`` no envía nada directamente; mete el envío en una cola de
    asyncio con ``call_soon_threadsafe`` (seguro desde cualquier hilo y sin
    bloquear al caso de uso). Un único despachador consume esa cola en orden,
    así cada pantalla recibe los eventos exactamente en el orden en que
    ocurrieron.
    """

    def __init__(self) -> None:
        self._clientes: set[ConexionWebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pendientes: asyncio.Queue[Trabajo] | None = None
        self._despachador: asyncio.Task[None] | None = None

    # ------------------------------------------------------- ciclo de vida
    async def iniciar(self) -> None:
        """Se llama al arrancar el servidor, dentro del event loop."""
        self._loop = asyncio.get_running_loop()
        self._pendientes = asyncio.Queue()
        self._despachador = asyncio.create_task(self._despachar(), name="difusion-websocket")

    async def detener(self) -> None:
        self._loop = None
        if self._despachador is not None:
            self._despachador.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._despachador
        self._clientes.clear()

    async def _despachar(self) -> None:
        assert self._pendientes is not None
        while True:
            trabajo = await self._pendientes.get()
            await trabajo()

    # ------------------------------------------------------------ clientes
    @property
    def conectados(self) -> int:
        return len(self._clientes)

    async def conectar(self, websocket: ConexionWebSocket, instantanea: Callable[[], Json]) -> None:
        """Acepta la conexión y, en turno con los demás envíos, le manda el estado actual."""
        await websocket.accept()
        self._encolar(lambda: self._dar_bienvenida(websocket, instantanea))

    def desconectar(self, websocket: ConexionWebSocket) -> None:
        self._clientes.discard(websocket)

    async def _dar_bienvenida(self, websocket: ConexionWebSocket, instantanea: Callable[[], Json]) -> None:
        try:
            await websocket.send_json(await asyncio.to_thread(instantanea))
        except Exception:  # se desconectó antes de recibir nada
            return
        self._clientes.add(websocket)

    # ------------------------------------------------------------ Observer
    @override
    def notificar(self, evento: EventoTurno) -> None:
        loop = self._loop
        if loop is None:  # servidor detenido: no hay pantallas a quién avisar
            return
        mensaje = evento_a_dict(evento)  # se serializa ya, con la foto exacta de este instante
        loop.call_soon_threadsafe(self._encolar, lambda: self.difundir(mensaje))

    def _encolar(self, trabajo: Trabajo) -> None:
        if self._pendientes is None:
            raise RuntimeError("WebSocketNotificador.iniciar() no se ha llamado.")
        self._pendientes.put_nowait(trabajo)

    async def difundir(self, mensaje: Json) -> None:
        caidos: list[ConexionWebSocket] = []
        for websocket in list(self._clientes):
            try:
                await websocket.send_json(mensaje)
            except Exception:  # cliente que se fue sin cerrar bien: se descarta
                caidos.append(websocket)
        for websocket in caidos:
            self.desconectar(websocket)
