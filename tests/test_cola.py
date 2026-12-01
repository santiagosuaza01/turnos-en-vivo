"""Patrón Strategy inyectado en la Cola."""

from collections.abc import Iterable
from datetime import timedelta

import pytest

from tests.dobles import INICIO_JORNADA, nuevo_turno
from turnos.domain import (
    Cola,
    ColaVacia,
    ConPrioridad,
    CreadorTurnoCita,
    CreadorTurnoGeneral,
    CreadorTurnoPreferencial,
    EstrategiaOrden,
    PorLlegada,
    Turno,
)


def minuto(n: int):
    return INICIO_JORNADA + timedelta(minutes=n)


@pytest.fixture
def llegadas() -> list[Turno]:
    """G-001 (min 0), P-001 (min 1), G-002 (min 2), C-001 (min 3), P-002 (min 4), en desorden."""
    general, preferencial, cita = CreadorTurnoGeneral(), CreadorTurnoPreferencial(), CreadorTurnoCita()
    turnos = [
        general.emitir(1, minuto(0)),
        preferencial.emitir(1, minuto(1)),
        general.emitir(2, minuto(2)),
        cita.emitir(1, minuto(3)),
        preferencial.emitir(2, minuto(4)),
    ]
    for turno_id, turno in enumerate(turnos, start=1):
        turno.asignar_id(turno_id)
    return [turnos[3], turnos[0], turnos[4], turnos[2], turnos[1]]


def codigos(turnos: Iterable[Turno]) -> list[str]:
    return [t.codigo for t in turnos]


def test_por_llegada_es_fifo(llegadas: list[Turno]) -> None:
    assert codigos(PorLlegada().ordenar(llegadas)) == ["G-001", "P-001", "G-002", "C-001", "P-002"]


def test_con_prioridad_pone_preferenciales_primero(llegadas: list[Turno]) -> None:
    assert codigos(ConPrioridad().ordenar(llegadas)) == ["P-001", "P-002", "G-001", "G-002", "C-001"]


def test_empate_de_hora_se_resuelve_por_id() -> None:
    a = nuevo_turno(codigo="G-001", id=2)
    b = nuevo_turno(codigo="G-002", id=1)
    assert codigos(PorLlegada().ordenar([a, b])) == ["G-002", "G-001"]


def test_ordenar_no_modifica_la_lista_original(llegadas: list[Turno]) -> None:
    copia = list(llegadas)
    ConPrioridad().ordenar(llegadas)
    assert llegadas == copia


def test_la_misma_cola_cambia_de_comportamiento_segun_la_estrategia(llegadas: list[Turno]) -> None:
    assert Cola(PorLlegada(), llegadas).siguiente().codigo == "G-001"
    assert Cola(ConPrioridad(), llegadas).siguiente().codigo == "P-001"


def test_la_cola_acepta_cualquier_estrategia() -> None:
    """La Cola depende de la abstracción, no de las estrategias concretas."""

    class UltimoPrimero(EstrategiaOrden):
        nombre = "lifo"
        descripcion = "El último en llegar primero"

        def ordenar(self, turnos: Iterable[Turno]) -> list[Turno]:
            return sorted(turnos, key=lambda t: t.creado_en, reverse=True)

    cola = Cola(UltimoPrimero())
    cola.agregar(nuevo_turno(codigo="G-001", creado_en=minuto(0)))
    cola.agregar(nuevo_turno(codigo="G-002", creado_en=minuto(1)))
    assert cola.siguiente().codigo == "G-002"
    assert cola.instantanea().estrategia == "El último en llegar primero"


def test_la_cola_separa_espera_de_atencion_y_omite_finalizados(llegadas: list[Turno]) -> None:
    g1, p1, g2 = sorted(llegadas, key=lambda t: t.id or 0)[:3]
    p1.llamar("Puesto 1", minuto(10))
    g1.llamar("Puesto 2", minuto(11))
    g2.cancelar(minuto(12))
    cola = Cola(ConPrioridad(), llegadas)
    assert codigos(cola.en_espera()) == ["P-002", "C-001"]
    assert codigos(cola.en_atencion()) == ["G-001", "P-001"]  # el más reciente primero
    assert len(cola) == 2


def test_cola_vacia() -> None:
    with pytest.raises(ColaVacia):
        Cola(PorLlegada()).siguiente()


def test_instantanea_y_posicion(llegadas: list[Turno]) -> None:
    foto = Cola(ConPrioridad(), llegadas).instantanea()
    assert codigos(foto.en_espera) == ["P-001", "P-002", "G-001", "G-002", "C-001"]
    assert foto.en_atencion == ()
    assert foto.estrategia == "Preferenciales primero"
    g2 = next(t for t in llegadas if t.codigo == "G-002")
    assert foto.posicion_de(g2.id) == 3
    assert foto.posicion_de(999) is None
