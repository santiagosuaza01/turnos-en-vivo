"""Dobles de prueba compartidos.

``RepositorioEnMemoria`` y ``NotificadorEspia`` son adaptadores falsos de los
puertos: permiten probar la aplicación sin SQLite ni WebSocket, que es
justamente la promesa de la arquitectura hexagonal.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import override

from turnos.application import (
    AtenderTurno,
    CancelarTurno,
    ConsultarEstadoCola,
    LlamarSiguiente,
    ListarTiposDeTurno,
    Reloj,
    ServicioTurnos,
    SolicitarTurno,
)
from turnos.domain import (
    ConPrioridad,
    CreadorTurnoCita,
    CreadorTurnoGeneral,
    CreadorTurnoPreferencial,
    EstrategiaOrden,
    EventoTurno,
    Notificador,
    Prioridad,
    RegistroFabricas,
    TipoEvento,
    Turno,
    TurnoNoEncontrado,
    TurnoRepository,
)

INICIO_JORNADA = datetime(2026, 12, 1, 8, 0, 0)


class RelojFalso:
    """Reloj controlable: cada lectura avanza un segundo.

    Así el orden de llegada de los turnos en las pruebas es determinista.
    """

    def __init__(self, inicio: datetime = INICIO_JORNADA, paso: timedelta = timedelta(seconds=1)) -> None:
        self.actual = inicio
        self._paso = paso

    def __call__(self) -> datetime:
        valor = self.actual
        self.actual += self._paso
        return valor

    def avanzar(self, delta: timedelta) -> None:
        self.actual += delta


def nuevo_turno(**cambios: object) -> Turno:
    """Turno general en espera, con valores por defecto sobreescribibles."""
    datos: dict[str, object] = {
        "codigo": "G-001",
        "tipo": "GENERAL",
        "secuencia": 1,
        "prioridad": Prioridad.NORMAL,
        "creado_en": INICIO_JORNADA,
    }
    datos.update(cambios)
    return Turno(**datos)  # type: ignore[arg-type]


class RepositorioEnMemoria(TurnoRepository):
    def __init__(self) -> None:
        self._turnos: dict[int, Turno] = {}
        self._siguiente_id = 1

    @override
    def guardar(self, turno: Turno) -> Turno:
        if turno.id is None:
            turno.asignar_id(self._siguiente_id)
            self._siguiente_id += 1
        elif turno.id not in self._turnos:
            raise TurnoNoEncontrado(turno.id)
        self._turnos[turno.id] = turno  # type: ignore[index]
        return turno

    @override
    def obtener(self, turno_id: int) -> Turno:
        try:
            return self._turnos[turno_id]
        except KeyError:
            raise TurnoNoEncontrado(turno_id) from None

    @override
    def listar_activos(self) -> list[Turno]:
        return [t for t in self._turnos.values() if not t.es_final]

    @override
    def siguiente_secuencia(self, tipo: str, fecha: date) -> int:
        usados = (t.secuencia for t in self._turnos.values() if t.tipo == tipo and t.creado_en.date() == fecha)
        return max(usados, default=0) + 1


class NotificadorEspia(Notificador):
    """Observador que solo recuerda lo que recibió."""

    def __init__(self) -> None:
        self.eventos: list[EventoTurno] = []

    @override
    def notificar(self, evento: EventoTurno) -> None:
        self.eventos.append(evento)

    @property
    def tipos(self) -> list[TipoEvento]:
        return [e.tipo for e in self.eventos]

    @property
    def ultimo(self) -> EventoTurno:
        return self.eventos[-1]


def registro_estandar() -> RegistroFabricas:
    return RegistroFabricas([CreadorTurnoGeneral(), CreadorTurnoPreferencial(), CreadorTurnoCita()])


def armar_servicio(
    *,
    repositorio: TurnoRepository,
    notificador: Notificador,
    estrategia: EstrategiaOrden | None = None,
    reloj: Reloj | None = None,
    fabricas: RegistroFabricas | None = None,
) -> ServicioTurnos:
    """Mini composition root para las pruebas (en producción esto vive en turnos/main.py)."""
    reloj = RelojFalso() if reloj is None else reloj
    fabricas = registro_estandar() if fabricas is None else fabricas
    consulta = ConsultarEstadoCola(repositorio=repositorio, estrategia=estrategia or ConPrioridad())
    comunes = {"repositorio": repositorio, "consulta": consulta, "notificador": notificador, "reloj": reloj}
    return ServicioTurnos(
        solicitar=SolicitarTurno(fabricas=fabricas, **comunes),
        llamar_siguiente=LlamarSiguiente(**comunes),
        atender=AtenderTurno(**comunes),
        cancelar=CancelarTurno(**comunes),
        consultar=consulta,
        listar_tipos=ListarTiposDeTurno(fabricas=fabricas),
    )
