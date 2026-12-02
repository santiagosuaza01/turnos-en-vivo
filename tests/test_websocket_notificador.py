"""WebSocketNotificador aislado de FastAPI, con WebSockets falsos."""

import asyncio
import logging
import threading
from collections.abc import Callable
from typing import Any

import pytest

from tests.dobles import nuevo_turno
from turnos.domain import EstadoCola, EventoTurno, TipoEvento
from turnos.infrastructure.websocket_notificador import WebSocketNotificador


class WebSocketFalso:
    """Por defecto nunca falla al enviar: simula un transporte que, tras un cierre
    abrupto, pierde en silencio lo que se le envía en vez de lanzar un error."""

    def __init__(self, falla_tras: int | None = None) -> None:
        self.recibidos: list[dict[str, Any]] = []
        self.aceptado = False
        self.cerrado_con: int | None = None
        self._falla_tras = falla_tras

    async def accept(self) -> None:
        self.aceptado = True

    async def send_json(self, data: dict[str, Any]) -> None:
        if self._falla_tras is not None and len(self.recibidos) >= self._falla_tras:
            raise RuntimeError("conexión cerrada")
        await asyncio.sleep(0)  # cede el control, como un envío real
        self.recibidos.append(data)

    async def close(self, code: int = 1000) -> None:
        self.cerrado_con = code


def evento(codigo: str) -> EventoTurno:
    return EventoTurno(TipoEvento.TURNO_SOLICITADO, nuevo_turno(codigo=codigo), EstadoCola((), (), "prueba"))


async def esperar(condicion: Callable[[], bool], segundos: float = 2.0) -> None:
    async with asyncio.timeout(segundos):
        while not condicion():
            await asyncio.sleep(0.005)


def test_sin_servidor_iniciado_notificar_no_falla() -> None:
    WebSocketNotificador().notificar(evento("G-001"))  # no hay loop: simplemente no hay a quién avisar


def test_difunde_en_orden_desde_otro_hilo_y_descarta_clientes_caidos() -> None:
    async def escenario() -> None:
        notificador = WebSocketNotificador()
        await notificador.iniciar()
        a, b = WebSocketFalso(), WebSocketFalso()
        roto = WebSocketFalso(falla_tras=1)  # recibe la bienvenida y luego "se cae"
        for ws in (a, b, roto):
            await notificador.conectar(ws, lambda: {"evento": "estado_inicial"})
        await esperar(lambda: notificador.conectados == 3)

        # Los casos de uso notifican desde hilos del servidor, no desde el event loop.
        codigos = [f"G-{n:03d}" for n in range(1, 21)]
        await asyncio.to_thread(lambda: [notificador.notificar(evento(c)) for c in codigos])
        await esperar(lambda: len(a.recibidos) == 21 and len(b.recibidos) == 21)

        for ws in (a, b):
            assert ws.aceptado
            assert ws.recibidos[0] == {"evento": "estado_inicial"}
            assert [m["turno"]["codigo"] for m in ws.recibidos[1:]] == codigos  # orden exacto
        assert notificador.conectados == 2  # el roto fue descartado
        await notificador.detener()
        assert notificador.conectados == 0

    asyncio.run(escenario())


def test_cliente_que_falla_en_la_bienvenida_no_queda_registrado() -> None:
    async def escenario() -> None:
        notificador = WebSocketNotificador()
        await notificador.iniciar()
        await notificador.conectar(WebSocketFalso(falla_tras=0), lambda: {"evento": "estado_inicial"})
        sano = WebSocketFalso()
        await notificador.conectar(sano, lambda: {"evento": "estado_inicial"})
        await esperar(lambda: len(sano.recibidos) == 1)
        assert notificador.conectados == 1
        await notificador.detener()

    asyncio.run(escenario())


def test_pantalla_que_se_va_antes_de_su_bienvenida_no_queda_registrada() -> None:
    """Auditoría (punto 7): antes quedaba registrada DESPUÉS de desconectarse (cliente zombi)."""

    async def escenario() -> None:
        notificador = WebSocketNotificador()
        await notificador.iniciar()
        liberar = threading.Event()

        def instantanea_lenta() -> dict[str, Any]:
            liberar.wait(timeout=2)
            return {"evento": "estado_inicial"}

        fugaz = WebSocketFalso()
        await notificador.conectar(fugaz, instantanea_lenta)
        await asyncio.sleep(0.01)  # el despachador ya está preparando su bienvenida
        notificador.desconectar(fugaz)  # la pestaña se cerró antes de recibirla
        liberar.set()

        sano = WebSocketFalso()
        await notificador.conectar(sano, lambda: {"evento": "estado_inicial"})
        await esperar(lambda: len(sano.recibidos) == 1)  # la cola es FIFO: la de `fugaz` ya terminó
        assert notificador.conectados == 1

        await notificador.difundir({"evento": "turno_llamado"})
        assert {"evento": "turno_llamado"} not in fugaz.recibidos
        await notificador.detener()

    asyncio.run(escenario())


def test_si_falla_el_estado_inicial_se_cierra_la_conexion_para_que_el_navegador_reintente(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Auditoría (punto 7): antes el error se tomaba como desconexión y se silenciaba; el
    socket quedaba abierto pero sin registrar, con la pantalla "En vivo" y congelada."""

    def instantanea_rota() -> dict[str, Any]:
        raise RuntimeError("base de datos bloqueada")

    async def escenario() -> WebSocketFalso:
        notificador = WebSocketNotificador()
        await notificador.iniciar()
        ws = WebSocketFalso()
        await notificador.conectar(ws, instantanea_rota)
        await esperar(lambda: ws.cerrado_con is not None)
        assert notificador.conectados == 0
        await notificador.detener()
        return ws

    with caplog.at_level(logging.ERROR):
        ws = asyncio.run(escenario())
    assert ws.cerrado_con == 1011  # "error interno": el cliente se reconecta solo (comun.js)
    assert "base de datos bloqueada" in caplog.text
