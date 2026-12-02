"""Adaptador de entrada FastAPI + WebSocket, armado por el composition root real."""

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from turnos.main import crear_aplicacion, crear_estrategia
from turnos.domain import ConPrioridad, PorLlegada


@pytest.fixture
def cliente(tmp_path: Path) -> Iterator[TestClient]:
    app = crear_aplicacion(ruta_db=str(tmp_path / "turnos.db"), estrategia="prioridad")
    with TestClient(app) as cliente:  # `with` ejecuta el lifespan (arranca el notificador)
        yield cliente


def pedir(cliente: TestClient, tipo: str) -> dict[str, Any]:
    respuesta = cliente.post("/api/turnos", json={"tipo": tipo})
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def esperar(condicion, segundos: float = 2.0) -> None:  # type: ignore[no-untyped-def]
    limite = time.monotonic() + segundos
    while not condicion():
        assert time.monotonic() < limite, "la condición no se cumplió a tiempo"
        time.sleep(0.01)


# ------------------------------------------------------------------ páginas


@pytest.mark.parametrize(
    ("ruta", "titulo"),
    [("/", "Turnos en vivo"), ("/kiosko", "Kiosko"), ("/operador", "Operador"), ("/pantalla", "Pantalla")],
)
def test_sirve_las_pantallas(cliente: TestClient, ruta: str, titulo: str) -> None:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert f"<title>{titulo}" in respuesta.text


@pytest.mark.parametrize("recurso", ["/static/comun.js", "/static/estilos.css"])
def test_sirve_recursos_estaticos(cliente: TestClient, recurso: str) -> None:
    assert cliente.get(recurso).status_code == 200


# --------------------------------------------------------------------- REST


def test_tipos_disponibles(cliente: TestClient) -> None:
    tipos = cliente.get("/api/tipos").json()
    assert [(t["tipo"], t["prefijo"], t["etiqueta"]) for t in tipos] == [
        ("GENERAL", "G", "General"),
        ("PREFERENCIAL", "P", "Preferencial"),
        ("CITA", "C", "Con cita"),
    ]
    assert all(t["descripcion"] for t in tipos)


def test_solicitar_turno_devuelve_ticket_y_turnos_antes(cliente: TestClient) -> None:
    primero = pedir(cliente, "GENERAL")
    assert primero["codigo"] == "G-001"
    assert primero["estado"] == "ESPERANDO"
    assert primero["turnos_antes"] == 0
    assert pedir(cliente, "GENERAL")["turnos_antes"] == 1
    assert pedir(cliente, "preferencial")["turnos_antes"] == 0  # con prioridad se adelanta


def test_turnos_antes_es_atomico_aunque_un_operador_llame_en_paralelo(tmp_path: Path) -> None:
    """Auditoría (punto 6): la API hacía dos llamadas al Facade (pedir turno y luego
    consultar la cola). Si entre ambas un operador llamaba ese turno, el kiosko recibía
    ``turnos_antes = null`` y mostraba "¡Usted es el siguiente!" a alguien ya llamado."""
    app = crear_aplicacion(ruta_db=str(tmp_path / "carrera.db"), estrategia="llegada")
    with TestClient(app) as cliente:
        alto = threading.Event()

        def operador() -> None:
            while not alto.is_set():
                cliente.post("/api/turnos/siguiente", json={"puesto": "Silla 1"})

        hilo = threading.Thread(target=operador)
        hilo.start()
        try:
            sin_posicion = [t for t in (pedir(cliente, "GENERAL") for _ in range(200)) if t["turnos_antes"] is None]
        finally:
            alto.set()
            hilo.join()
    assert sin_posicion == []


@pytest.mark.parametrize(
    ("cuerpo", "codigo"),
    [({"tipo": "VIP"}, 422), ({}, 422), ({"tipo": ""}, 422)],
    ids=["tipo_desconocido", "sin_tipo", "tipo_vacio"],
)
def test_solicitud_invalida(cliente: TestClient, cuerpo: dict[str, str], codigo: int) -> None:
    assert cliente.post("/api/turnos", json=cuerpo).status_code == codigo


def test_errores_de_dominio_se_traducen_a_http(cliente: TestClient) -> None:
    vacia = cliente.post("/api/turnos/siguiente", json={"puesto": "Silla 1"})
    assert vacia.status_code == 409
    assert vacia.json() == {"detail": "No hay turnos en espera.", "error": "ColaVacia"}

    assert cliente.post("/api/turnos/999/atender").status_code == 404

    turno = pedir(cliente, "GENERAL")
    invalida = cliente.post(f"/api/turnos/{turno['id']}/atender")
    assert invalida.status_code == 409
    assert invalida.json()["error"] == "TransicionInvalida"

    assert cliente.post("/api/turnos/siguiente", json={"puesto": "   "}).status_code == 422


def test_flujo_completo_por_http(cliente: TestClient) -> None:
    general = pedir(cliente, "GENERAL")
    pedir(cliente, "PREFERENCIAL")

    llamado = cliente.post("/api/turnos/siguiente", json={"puesto": "Silla 2"}).json()
    assert (llamado["codigo"], llamado["estado"], llamado["puesto"]) == ("P-001", "LLAMADO", "Silla 2")

    cola = cliente.get("/api/cola").json()
    assert [t["codigo"] for t in cola["en_atencion"]] == ["P-001"]
    assert [t["codigo"] for t in cola["en_espera"]] == ["G-001"]
    assert cola["estrategia"] == "Preferenciales primero"

    assert cliente.post(f"/api/turnos/{llamado['id']}/atender").json()["estado"] == "ATENDIDO"
    assert cliente.post(f"/api/turnos/{general['id']}/cancelar").json()["estado"] == "CANCELADO"
    assert cliente.get("/api/cola").json() == {"estrategia": "Preferenciales primero", "en_espera": [], "en_atencion": []}


# ---------------------------------------------------------------- WebSocket


def test_websocket_recibe_estado_inicial_y_cada_cambio_en_orden(cliente: TestClient) -> None:
    pedir(cliente, "CITA")  # ya existía antes de conectar la pantalla
    with cliente.websocket_connect("/ws") as pantalla:
        inicial = pantalla.receive_json()
        assert inicial["evento"] == "estado_inicial"
        assert [t["codigo"] for t in inicial["cola"]["en_espera"]] == ["C-001"]

        turno = pedir(cliente, "GENERAL")
        solicitado = pantalla.receive_json()
        assert solicitado["evento"] == "turno_solicitado"
        assert solicitado["turno"]["codigo"] == "G-001"
        assert [t["codigo"] for t in solicitado["cola"]["en_espera"]] == ["C-001", "G-001"]

        cliente.post("/api/turnos/siguiente", json={"puesto": "Silla 1"})
        llamado = pantalla.receive_json()
        assert llamado["evento"] == "turno_llamado"
        assert (llamado["turno"]["codigo"], llamado["turno"]["puesto"]) == ("C-001", "Silla 1")

        cliente.post(f"/api/turnos/{turno['id']}/cancelar")
        assert pantalla.receive_json()["evento"] == "turno_cancelado"

        cliente.post(f"/api/turnos/{llamado['turno']['id']}/atender")
        atendido = pantalla.receive_json()
        assert atendido["evento"] == "turno_atendido"
        assert atendido["cola"] == {"estrategia": "Preferenciales primero", "en_espera": [], "en_atencion": []}


def test_websocket_difunde_a_todas_las_pantallas(cliente: TestClient) -> None:
    notificador = cliente.app.state.notificador_ws  # type: ignore[attr-defined]
    with cliente.websocket_connect("/ws") as kiosko, cliente.websocket_connect("/ws") as pantalla:
        kiosko.receive_json()
        pantalla.receive_json()
        assert notificador.conectados == 2
        pedir(cliente, "PREFERENCIAL")
        assert kiosko.receive_json()["turno"]["codigo"] == "P-001"
        assert pantalla.receive_json()["turno"]["codigo"] == "P-001"
    esperar(lambda: notificador.conectados == 0)


def test_una_pantalla_que_se_va_no_rompe_a_las_demas(cliente: TestClient) -> None:
    notificador = cliente.app.state.notificador_ws  # type: ignore[attr-defined]
    with cliente.websocket_connect("/ws") as pantalla:
        pantalla.receive_json()
        with cliente.websocket_connect("/ws") as fugaz:
            fugaz.receive_json()
        esperar(lambda: notificador.conectados == 1)
        pedir(cliente, "GENERAL")
        assert pantalla.receive_json()["evento"] == "turno_solicitado"


# --------------------------------------------------------- composition root


def test_la_estrategia_se_elige_en_el_composition_root(tmp_path: Path) -> None:
    app = crear_aplicacion(ruta_db=str(tmp_path / "llegada.db"), estrategia="llegada")
    with TestClient(app) as cliente:
        pedir(cliente, "GENERAL")
        pedir(cliente, "PREFERENCIAL")
        llamado = cliente.post("/api/turnos/siguiente", json={"puesto": "Silla 1"}).json()
        assert llamado["codigo"] == "G-001"
        assert cliente.get("/api/cola").json()["estrategia"] == "Por orden de llegada"


def test_crear_estrategia() -> None:
    assert isinstance(crear_estrategia("Prioridad"), ConPrioridad)
    assert isinstance(crear_estrategia("llegada"), PorLlegada)
    with pytest.raises(ValueError, match="Opciones"):
        crear_estrategia("azar")


def test_los_datos_sobreviven_a_un_reinicio_del_servidor(tmp_path: Path) -> None:
    ruta = str(tmp_path / "turnos.db")
    with TestClient(crear_aplicacion(ruta_db=ruta)) as cliente:
        pedir(cliente, "GENERAL")
    with TestClient(crear_aplicacion(ruta_db=ruta)) as cliente:
        assert [t["codigo"] for t in cliente.get("/api/cola").json()["en_espera"]] == ["G-001"]
        assert pedir(cliente, "GENERAL")["codigo"] == "G-002"
