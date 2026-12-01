"""Contrato del puerto TurnoRepository + pruebas propias del adaptador SQLite.

Las pruebas de contrato se ejecutan contra las DOS implementaciones del puerto:
si ambas pasan, la aplicación puede usar cualquiera sin enterarse.
"""

import threading
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest

from tests.dobles import INICIO_JORNADA, NotificadorEspia, RelojFalso, RepositorioEnMemoria, armar_servicio
from turnos.domain import (
    CreadorTurnoGeneral,
    CreadorTurnoPreferencial,
    Prioridad,
    TurnoNoEncontrado,
    TurnoRepository,
)
from turnos.infrastructure.sqlite_repositorio import SQLiteTurnoRepository

HOY = INICIO_JORNADA.date()
MAS_TARDE = INICIO_JORNADA + timedelta(minutes=7)


@pytest.fixture(params=["memoria", "sqlite"])
def repositorio(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[TurnoRepository]:
    if request.param == "memoria":
        yield RepositorioEnMemoria()
        return
    repo = SQLiteTurnoRepository(tmp_path / "turnos.db")
    yield repo
    repo.cerrar()


# ------------------------------------------------------------------ contrato


def test_guardar_asigna_id_y_obtener_lo_reconstruye(repositorio: TurnoRepository) -> None:
    turno = repositorio.guardar(CreadorTurnoPreferencial().emitir(4, INICIO_JORNADA))
    assert turno.id is not None
    leido = repositorio.obtener(turno.id)
    assert (leido.id, leido.codigo, leido.tipo, leido.secuencia, leido.prioridad) == (
        turno.id,
        "P-004",
        "PREFERENCIAL",
        4,
        Prioridad.ALTA,
    )
    assert leido.estado.nombre == "ESPERANDO"
    assert leido.creado_en == INICIO_JORNADA
    assert leido.puesto is None


def test_guardar_un_turno_existente_actualiza_su_estado(repositorio: TurnoRepository) -> None:
    turno = repositorio.guardar(CreadorTurnoGeneral().emitir(1, INICIO_JORNADA))
    turno.llamar("Silla 3", MAS_TARDE)
    repositorio.guardar(turno)
    leido = repositorio.obtener(turno.id)  # type: ignore[arg-type]
    assert leido.estado.nombre == "LLAMADO"
    assert leido.puesto == "Silla 3"
    assert leido.actualizado_en == MAS_TARDE
    assert len(repositorio.listar_activos()) == 1  # no se duplicó


def test_el_estado_leido_sigue_aplicando_sus_reglas(repositorio: TurnoRepository) -> None:
    turno = repositorio.guardar(CreadorTurnoGeneral().emitir(1, INICIO_JORNADA))
    turno.llamar("Silla 1", MAS_TARDE)
    repositorio.guardar(turno)
    leido = repositorio.obtener(turno.id)  # type: ignore[arg-type]
    leido.atender(MAS_TARDE)  # Llamado -> Atendido es válido tras reconstruir
    assert leido.estado.nombre == "ATENDIDO"


def test_obtener_inexistente(repositorio: TurnoRepository) -> None:
    with pytest.raises(TurnoNoEncontrado):
        repositorio.obtener(12345)


def test_actualizar_inexistente(repositorio: TurnoRepository) -> None:
    fantasma = CreadorTurnoGeneral().emitir(1, INICIO_JORNADA)
    fantasma.asignar_id(777)
    with pytest.raises(TurnoNoEncontrado):
        repositorio.guardar(fantasma)


def test_listar_activos_excluye_finalizados_y_respeta_creacion(repositorio: TurnoRepository) -> None:
    general = CreadorTurnoGeneral()
    turnos = [repositorio.guardar(general.emitir(n, INICIO_JORNADA + timedelta(seconds=n))) for n in range(1, 5)]
    turnos[0].llamar("Silla 1", MAS_TARDE)
    turnos[1].cancelar(MAS_TARDE)
    turnos[2].llamar("Silla 2", MAS_TARDE)
    turnos[2].atender(MAS_TARDE)
    for turno in turnos[:3]:
        repositorio.guardar(turno)
    activos = repositorio.listar_activos()
    assert [(t.codigo, t.estado.nombre) for t in activos] == [("G-001", "LLAMADO"), ("G-004", "ESPERANDO")]


def test_siguiente_secuencia_por_tipo_y_por_dia(repositorio: TurnoRepository) -> None:
    assert repositorio.siguiente_secuencia("GENERAL", HOY) == 1
    repositorio.guardar(CreadorTurnoGeneral().emitir(1, INICIO_JORNADA))
    repositorio.guardar(CreadorTurnoGeneral().emitir(2, INICIO_JORNADA))
    assert repositorio.siguiente_secuencia("GENERAL", HOY) == 3
    assert repositorio.siguiente_secuencia("PREFERENCIAL", HOY) == 1
    assert repositorio.siguiente_secuencia("GENERAL", HOY + timedelta(days=1)) == 1


# ------------------------------------------------------------- solo SQLite


def test_sqlite_persiste_entre_reinicios(tmp_path: Path) -> None:
    ruta = tmp_path / "turnos.db"
    repo = SQLiteTurnoRepository(ruta)
    turno = repo.guardar(CreadorTurnoGeneral().emitir(1, INICIO_JORNADA))
    turno.llamar("Silla 1", MAS_TARDE)
    repo.guardar(turno)
    repo.cerrar()

    reabierto = SQLiteTurnoRepository(ruta)  # simula reiniciar el servidor
    leido = reabierto.obtener(turno.id)  # type: ignore[arg-type]
    assert (leido.codigo, leido.estado.nombre, leido.puesto) == ("G-001", "LLAMADO", "Silla 1")
    assert reabierto.siguiente_secuencia("GENERAL", HOY) == 2
    reabierto.cerrar()


def test_sqlite_en_memoria() -> None:
    repo = SQLiteTurnoRepository(":memory:")
    repo.guardar(CreadorTurnoGeneral().emitir(1, INICIO_JORNADA))
    assert len(repo.listar_activos()) == 1
    repo.cerrar()


def test_servicio_completo_sobre_sqlite_con_hilos(tmp_path: Path) -> None:
    """Integración: Facade + casos de uso + SQLite, con peticiones concurrentes."""
    repo = SQLiteTurnoRepository(tmp_path / "turnos.db")
    espia = NotificadorEspia()
    servicio = armar_servicio(repositorio=repo, notificador=espia, reloj=RelojFalso())

    pedidos = ["GENERAL"] * 15 + ["PREFERENCIAL"] * 5
    hilos = [threading.Thread(target=servicio.solicitar_turno, args=(tipo,)) for tipo in pedidos]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    estado = servicio.estado_cola()
    assert len(estado.en_espera) == 20
    assert sorted(t.codigo for t in estado.en_espera if t.tipo == "GENERAL") == [f"G-{n:03d}" for n in range(1, 16)]
    assert [t.codigo for t in estado.en_espera[:5]] == [f"P-{n:03d}" for n in range(1, 6)]

    llamado = servicio.llamar_siguiente("Silla 1")
    servicio.atender(llamado.id)  # type: ignore[arg-type]
    assert repo.obtener(llamado.id).estado.nombre == "ATENDIDO"  # type: ignore[arg-type]
    assert len(espia.eventos) == 22
    repo.cerrar()


def test_fecha_de_secuencia_es_la_del_turno(tmp_path: Path) -> None:
    repo = SQLiteTurnoRepository(tmp_path / "turnos.db")
    ayer = INICIO_JORNADA - timedelta(days=1)
    repo.guardar(CreadorTurnoGeneral().emitir(9, ayer))
    assert repo.siguiente_secuencia("GENERAL", ayer.date()) == 10
    assert repo.siguiente_secuencia("GENERAL", date(2026, 12, 1)) == 1
    repo.cerrar()
