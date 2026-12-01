"""Patrón Factory Method y registro de fábricas (OCP)."""

from datetime import datetime

import pytest

from tests.dobles import INICIO_JORNADA
from turnos.domain import (
    CreadorTurno,
    CreadorTurnoCita,
    CreadorTurnoGeneral,
    CreadorTurnoPreferencial,
    DatoInvalido,
    Esperando,
    Prioridad,
    RegistroFabricas,
    TipoTurnoDesconocido,
    TipoTurnoDuplicado,
    Turno,
)


@pytest.fixture
def registro() -> RegistroFabricas:
    return RegistroFabricas([CreadorTurnoGeneral(), CreadorTurnoPreferencial(), CreadorTurnoCita()])


@pytest.mark.parametrize(
    ("creador", "codigo", "tipo", "prioridad"),
    [
        (CreadorTurnoGeneral(), "G-001", "GENERAL", Prioridad.NORMAL),
        (CreadorTurnoPreferencial(), "P-001", "PREFERENCIAL", Prioridad.ALTA),
        (CreadorTurnoCita(), "C-001", "CITA", Prioridad.NORMAL),
    ],
)
def test_cada_fabrica_crea_su_tipo_de_turno(
    creador: CreadorTurno, codigo: str, tipo: str, prioridad: Prioridad
) -> None:
    turno = creador.emitir(1, INICIO_JORNADA)
    assert turno.codigo == codigo
    assert turno.tipo == tipo
    assert turno.prioridad == prioridad
    assert turno.secuencia == 1
    assert turno.creado_en == INICIO_JORNADA
    assert isinstance(turno.estado, Esperando)
    assert turno.id is None


@pytest.mark.parametrize(("secuencia", "codigo"), [(7, "G-007"), (42, "G-042"), (999, "G-999"), (1000, "G-1000")])
def test_codigo_con_tres_digitos_minimo(secuencia: int, codigo: str) -> None:
    assert CreadorTurnoGeneral().emitir(secuencia, INICIO_JORNADA).codigo == codigo


def test_secuencia_debe_ser_positiva() -> None:
    with pytest.raises(DatoInvalido):
        CreadorTurnoGeneral().emitir(0, INICIO_JORNADA)


def test_registro_busca_sin_importar_mayusculas(registro: RegistroFabricas) -> None:
    assert isinstance(registro.obtener("preferencial"), CreadorTurnoPreferencial)
    assert isinstance(registro.obtener(" Cita "), CreadorTurnoCita)
    assert "general" in registro
    assert len(registro) == 3


def test_tipo_desconocido(registro: RegistroFabricas) -> None:
    with pytest.raises(TipoTurnoDesconocido):
        registro.obtener("VIP")


def test_no_se_puede_registrar_un_tipo_dos_veces(registro: RegistroFabricas) -> None:
    with pytest.raises(TipoTurnoDuplicado):
        registro.registrar(CreadorTurnoGeneral())


def test_no_se_puede_repetir_prefijo(registro: RegistroFabricas) -> None:
    class CreadorGerencia(CreadorTurnoGeneral):
        tipo = "GERENCIA"  # mismo prefijo "G" que General

    with pytest.raises(TipoTurnoDuplicado):
        registro.registrar(CreadorGerencia())


def test_agregar_un_tipo_nuevo_sin_modificar_codigo_existente(registro: RegistroFabricas) -> None:
    """OCP: un tipo nuevo es una subclase nueva + un registro; nada más cambia."""

    class CreadorTurnoDomicilio(CreadorTurno):
        tipo = "DOMICILIO"
        prefijo = "D"
        etiqueta = "Servicio a domicilio"

        def crear_turno(self, codigo: str, secuencia: int, ahora: datetime) -> Turno:
            return Turno(
                codigo=codigo, tipo=self.tipo, secuencia=secuencia, prioridad=Prioridad.NORMAL, creado_en=ahora
            )

    registro.registrar(CreadorTurnoDomicilio())
    turno = registro.obtener("domicilio").emitir(3, INICIO_JORNADA)
    assert turno.codigo == "D-003"
    assert [c.prefijo for c in registro.creadores()] == ["G", "P", "C", "D"]


def test_creador_abstracto_no_se_puede_instanciar() -> None:
    with pytest.raises(TypeError):
        CreadorTurno()  # type: ignore[abstract]
