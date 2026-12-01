"""Patrón State: ciclo de vida del turno."""

from collections.abc import Callable
from datetime import datetime, timedelta

import pytest

from tests.dobles import INICIO_JORNADA, nuevo_turno
from turnos.domain import (
    Atendido,
    Cancelado,
    DatoInvalido,
    EstadoDesconocido,
    Esperando,
    EstadoTurno,
    Llamado,
    TransicionInvalida,
    Turno,
    estado_desde_nombre,
    nombres_estados_activos,
)

DESPUES = INICIO_JORNADA + timedelta(minutes=5)

ACCIONES: dict[str, Callable[[Turno], None]] = {
    "llamar": lambda t: t.llamar("Puesto 1", DESPUES),
    "atender": lambda t: t.atender(DESPUES),
    "cancelar": lambda t: t.cancelar(DESPUES),
}

# Camino válido para dejar un turno en cada estado.
CAMINOS: dict[str, list[str]] = {
    "ESPERANDO": [],
    "LLAMADO": ["llamar"],
    "ATENDIDO": ["llamar", "atender"],
    "CANCELADO": ["cancelar"],
}


def turno_en(estado: str) -> Turno:
    turno = nuevo_turno()
    for accion in CAMINOS[estado]:
        ACCIONES[accion](turno)
    return turno


def test_un_turno_nuevo_esta_esperando() -> None:
    turno = nuevo_turno()
    assert isinstance(turno.estado, Esperando)
    assert turno.en_espera and not turno.en_atencion and not turno.es_final
    assert turno.puesto is None
    assert turno.actualizado_en == turno.creado_en


def test_esperando_a_llamado_asigna_puesto_y_hora() -> None:
    turno = nuevo_turno()
    turno.llamar("  Silla 2 ", DESPUES)
    assert isinstance(turno.estado, Llamado)
    assert turno.puesto == "Silla 2"
    assert turno.actualizado_en == DESPUES
    assert turno.en_atencion and not turno.en_espera


def test_llamado_a_atendido() -> None:
    turno = turno_en("LLAMADO")
    turno.atender(DESPUES + timedelta(minutes=10))
    assert isinstance(turno.estado, Atendido)
    assert turno.es_final


@pytest.mark.parametrize("desde", ["ESPERANDO", "LLAMADO"])
def test_se_puede_cancelar_desde_esperando_y_llamado(desde: str) -> None:
    turno = turno_en(desde)
    turno.cancelar(DESPUES)
    assert isinstance(turno.estado, Cancelado)
    assert turno.es_final


TRANSICIONES_INVALIDAS = [
    ("ESPERANDO", "atender"),
    ("LLAMADO", "llamar"),
    ("ATENDIDO", "llamar"),
    ("ATENDIDO", "atender"),
    ("ATENDIDO", "cancelar"),
    ("CANCELADO", "llamar"),
    ("CANCELADO", "atender"),
    ("CANCELADO", "cancelar"),
]


@pytest.mark.parametrize(("desde", "accion"), TRANSICIONES_INVALIDAS)
def test_transicion_invalida_lanza_excepcion_y_no_cambia_el_estado(desde: str, accion: str) -> None:
    turno = turno_en(desde)
    with pytest.raises(TransicionInvalida) as error:
        ACCIONES[accion](turno)
    assert turno.estado.nombre == desde
    assert error.value.estado == desde
    assert error.value.accion == accion


def test_llamar_sin_puesto_es_dato_invalido() -> None:
    turno = nuevo_turno()
    with pytest.raises(DatoInvalido):
        turno.llamar("   ", DESPUES)
    assert isinstance(turno.estado, Esperando)


def test_el_turno_delega_en_su_estado() -> None:
    """Un estado nuevo se agrega sin tocar Turno: demuestra la delegación."""

    class EstadoEspia(EstadoTurno):
        nombre = "ESPIA"

        def __init__(self) -> None:
            self.llamadas: list[tuple[str, datetime]] = []

        def atender(self, turno: Turno, ahora: datetime) -> None:
            self.llamadas.append(("atender", ahora))

    espia = EstadoEspia()
    turno = nuevo_turno(estado=espia)
    turno.atender(DESPUES)
    assert espia.llamadas == [("atender", DESPUES)]
    with pytest.raises(TransicionInvalida):
        turno.llamar("Puesto 1", DESPUES)  # lo que no sobrescribe sigue siendo inválido


def test_estado_abstracto_no_se_puede_instanciar() -> None:
    with pytest.raises(TypeError):
        EstadoTurno()  # type: ignore[abstract]


@pytest.mark.parametrize("clase", [Esperando, Llamado, Atendido, Cancelado])
def test_estado_desde_nombre_reconstruye_cada_estado(clase: type[EstadoTurno]) -> None:
    estado = estado_desde_nombre(clase.nombre)  # type: ignore[arg-type]
    assert type(estado) is clase


def test_estado_desde_nombre_desconocido() -> None:
    with pytest.raises(EstadoDesconocido):
        estado_desde_nombre("PERDIDO")


def test_estados_activos_son_los_no_finales() -> None:
    assert set(nombres_estados_activos()) == {"ESPERANDO", "LLAMADO"}
