"""Capa de aplicación: casos de uso a través del Facade ServicioTurnos."""

import logging
import threading
from datetime import timedelta

import pytest

from tests.dobles import NotificadorEspia, RelojFalso, RepositorioEnMemoria, armar_servicio
from turnos.application import DifusorEventos, ServicioTurnos
from turnos.domain import (
    ColaVacia,
    ConPrioridad,
    EventoTurno,
    Notificador,
    PorLlegada,
    TipoEvento,
    TipoTurnoDesconocido,
    TransicionInvalida,
    TurnoNoEncontrado,
)


@pytest.fixture
def repositorio() -> RepositorioEnMemoria:
    return RepositorioEnMemoria()


@pytest.fixture
def espia() -> NotificadorEspia:
    return NotificadorEspia()


@pytest.fixture
def reloj() -> RelojFalso:
    return RelojFalso()


@pytest.fixture
def servicio(repositorio: RepositorioEnMemoria, espia: NotificadorEspia, reloj: RelojFalso) -> ServicioTurnos:
    return armar_servicio(repositorio=repositorio, notificador=espia, reloj=reloj, estrategia=ConPrioridad())


def codigos(turnos) -> list[str]:  # type: ignore[no-untyped-def]
    return [t.codigo for t in turnos]


# ------------------------------------------------------------ solicitar_turno


def test_solicitar_turno_emite_codigos_consecutivos_por_tipo(servicio: ServicioTurnos) -> None:
    emitidos = [servicio.solicitar_turno(t).turno for t in ("GENERAL", "general", "PREFERENCIAL", "CITA", "GENERAL")]
    assert codigos(emitidos) == ["G-001", "G-002", "P-001", "C-001", "G-003"]
    assert all(t.id is not None and t.en_espera for t in emitidos)


def test_solicitar_turno_notifica_con_la_cola_actualizada(
    servicio: ServicioTurnos, espia: NotificadorEspia
) -> None:
    turno = servicio.solicitar_turno("GENERAL").turno
    assert espia.tipos == [TipoEvento.TURNO_SOLICITADO]
    assert espia.ultimo.turno is turno
    assert codigos(espia.ultimo.cola.en_espera) == ["G-001"]


def test_el_ticket_dice_cuantos_hay_antes_con_la_misma_foto_que_reciben_las_pantallas(
    servicio: ServicioTurnos, espia: NotificadorEspia
) -> None:
    """Auditoría (punto 6): antes la API calculaba esto con una segunda llamada al Facade."""
    antes = []
    for tipo in ("GENERAL", "GENERAL", "PREFERENCIAL"):
        ticket = servicio.solicitar_turno(tipo)
        assert ticket.turnos_antes == espia.ultimo.cola.posicion_de(ticket.turno.id)
        antes.append(ticket.turnos_antes)
    assert antes == [0, 1, 0]  # con prioridad, el preferencial se adelanta


def test_tipo_desconocido_no_guarda_ni_notifica(
    servicio: ServicioTurnos, repositorio: RepositorioEnMemoria, espia: NotificadorEspia
) -> None:
    with pytest.raises(TipoTurnoDesconocido):
        servicio.solicitar_turno("VIP")
    assert repositorio.listar_activos() == []
    assert espia.eventos == []


def test_la_numeracion_se_reinicia_cada_dia(servicio: ServicioTurnos, reloj: RelojFalso) -> None:
    assert servicio.solicitar_turno("GENERAL").turno.codigo == "G-001"
    assert servicio.solicitar_turno("GENERAL").turno.codigo == "G-002"
    reloj.avanzar(timedelta(days=1))
    assert servicio.solicitar_turno("GENERAL").turno.codigo == "G-001"


# ----------------------------------------------------------- llamar_siguiente


def test_llamar_siguiente_con_prioridad_llama_primero_al_preferencial(
    servicio: ServicioTurnos, espia: NotificadorEspia
) -> None:
    servicio.solicitar_turno("GENERAL")
    servicio.solicitar_turno("PREFERENCIAL")
    llamado = servicio.llamar_siguiente("Silla 1")
    assert llamado.codigo == "P-001"
    assert llamado.puesto == "Silla 1"
    assert llamado.en_atencion
    assert espia.ultimo.tipo == TipoEvento.TURNO_LLAMADO
    assert codigos(espia.ultimo.cola.en_atencion) == ["P-001"]
    assert codigos(espia.ultimo.cola.en_espera) == ["G-001"]


def test_llamar_siguiente_por_llegada_respeta_el_orden(
    repositorio: RepositorioEnMemoria, espia: NotificadorEspia
) -> None:
    servicio = armar_servicio(repositorio=repositorio, notificador=espia, estrategia=PorLlegada())
    servicio.solicitar_turno("GENERAL")
    servicio.solicitar_turno("PREFERENCIAL")
    assert servicio.llamar_siguiente("Silla 1").codigo == "G-001"
    assert servicio.llamar_siguiente("Silla 2").codigo == "P-001"


def test_llamar_siguiente_con_cola_vacia(servicio: ServicioTurnos, espia: NotificadorEspia) -> None:
    with pytest.raises(ColaVacia):
        servicio.llamar_siguiente("Silla 1")
    assert espia.eventos == []


# ---------------------------------------------------------- atender / cancelar


def test_atender_un_turno_llamado_lo_saca_de_la_cola(servicio: ServicioTurnos, espia: NotificadorEspia) -> None:
    servicio.solicitar_turno("GENERAL")
    llamado = servicio.llamar_siguiente("Silla 1")
    atendido = servicio.atender(llamado.id)  # type: ignore[arg-type]
    assert atendido.estado.nombre == "ATENDIDO"
    assert espia.ultimo.tipo == TipoEvento.TURNO_ATENDIDO
    assert espia.ultimo.cola.en_atencion == ()
    assert servicio.estado_cola().en_espera == ()


def test_atender_un_turno_que_no_fue_llamado_es_invalido(
    servicio: ServicioTurnos, repositorio: RepositorioEnMemoria, espia: NotificadorEspia
) -> None:
    turno = servicio.solicitar_turno("GENERAL").turno
    eventos_antes = len(espia.eventos)
    with pytest.raises(TransicionInvalida):
        servicio.atender(turno.id)  # type: ignore[arg-type]
    assert repositorio.obtener(turno.id).estado.nombre == "ESPERANDO"  # type: ignore[arg-type]
    assert len(espia.eventos) == eventos_antes


@pytest.mark.parametrize("llamar_antes", [False, True], ids=["desde_esperando", "desde_llamado"])
def test_cancelar(servicio: ServicioTurnos, espia: NotificadorEspia, llamar_antes: bool) -> None:
    turno = servicio.solicitar_turno("CITA").turno
    if llamar_antes:
        servicio.llamar_siguiente("Consultorio 1")
    cancelado = servicio.cancelar(turno.id)  # type: ignore[arg-type]
    assert cancelado.estado.nombre == "CANCELADO"
    assert espia.ultimo.tipo == TipoEvento.TURNO_CANCELADO
    assert espia.ultimo.cola.en_espera == () and espia.ultimo.cola.en_atencion == ()


def test_no_se_puede_cancelar_un_turno_atendido(servicio: ServicioTurnos) -> None:
    servicio.solicitar_turno("GENERAL")
    turno = servicio.llamar_siguiente("Silla 1")
    servicio.atender(turno.id)  # type: ignore[arg-type]
    with pytest.raises(TransicionInvalida):
        servicio.cancelar(turno.id)  # type: ignore[arg-type]


@pytest.mark.parametrize("operacion", ["atender", "cancelar"])
def test_turno_inexistente(servicio: ServicioTurnos, operacion: str) -> None:
    with pytest.raises(TurnoNoEncontrado):
        getattr(servicio, operacion)(999)


# ------------------------------------------------------------- estado_cola


def test_estado_cola_refleja_todo_el_flujo(servicio: ServicioTurnos) -> None:
    g1 = servicio.solicitar_turno("GENERAL").turno
    servicio.solicitar_turno("PREFERENCIAL")
    g2 = servicio.solicitar_turno("GENERAL").turno
    servicio.solicitar_turno("CITA")
    servicio.llamar_siguiente("Silla 1")  # P-001
    servicio.cancelar(g1.id)  # type: ignore[arg-type]
    estado = servicio.estado_cola()
    assert codigos(estado.en_espera) == ["G-002", "C-001"]
    assert codigos(estado.en_atencion) == ["P-001"]
    assert estado.posicion_de(g2.id) == 0
    assert estado.estrategia == "Preferenciales primero"


def test_tipos_disponibles(servicio: ServicioTurnos) -> None:
    assert [(c.tipo, c.prefijo) for c in servicio.tipos_disponibles()] == [
        ("GENERAL", "G"),
        ("PREFERENCIAL", "P"),
        ("CITA", "C"),
    ]


def test_solicitudes_concurrentes_no_repiten_numero(servicio: ServicioTurnos) -> None:
    emitidos: list[str] = []
    candado = threading.Lock()

    def pedir() -> None:
        codigo = servicio.solicitar_turno("GENERAL").turno.codigo
        with candado:
            emitidos.append(codigo)

    hilos = [threading.Thread(target=pedir) for _ in range(50)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert sorted(emitidos) == [f"G-{n:03d}" for n in range(1, 51)]


# --------------------------------------------------------- Observer múltiple


class ObservadorRoto(Notificador):
    def notificar(self, evento: EventoTurno) -> None:
        raise RuntimeError("pantalla desconectada")


def test_difusor_reparte_el_evento_a_todos_los_observadores(repositorio: RepositorioEnMemoria) -> None:
    pantalla, log = NotificadorEspia(), NotificadorEspia()
    difusor = DifusorEventos([pantalla])
    difusor.suscribir(log)
    servicio = armar_servicio(repositorio=repositorio, notificador=difusor)
    servicio.solicitar_turno("GENERAL")
    difusor.desuscribir(log)
    servicio.solicitar_turno("GENERAL")
    assert len(pantalla.eventos) == 2
    assert len(log.eventos) == 1


def test_un_observador_que_falla_no_afecta_a_los_demas(
    repositorio: RepositorioEnMemoria, caplog: pytest.LogCaptureFixture
) -> None:
    pantalla = NotificadorEspia()
    servicio = armar_servicio(repositorio=repositorio, notificador=DifusorEventos([ObservadorRoto(), pantalla]))
    with caplog.at_level(logging.ERROR):
        turno = servicio.solicitar_turno("GENERAL").turno
    assert turno.codigo == "G-001"
    assert pantalla.tipos == [TipoEvento.TURNO_SOLICITADO]
    assert "pantalla desconectada" in caplog.text
