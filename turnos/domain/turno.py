"""Entidad Turno: el *contexto* del patrón State."""

from __future__ import annotations

from datetime import datetime
from enum import IntEnum

from turnos.domain.estados import Esperando, EstadoTurno
from turnos.domain.excepciones import DatoInvalido


class Prioridad(IntEnum):
    """Mayor valor = se atiende antes cuando la estrategia considera prioridades."""

    NORMAL = 0
    ALTA = 1


class Turno:
    """Un ticket emitido por el negocio.

    Las operaciones ``llamar``, ``atender`` y ``cancelar`` no deciden nada por sí
    mismas: delegan en el estado actual, que es quien sabe si la transición es
    válida y a qué estado pasar.
    """

    def __init__(
        self,
        *,
        codigo: str,
        tipo: str,
        secuencia: int,
        prioridad: int,
        creado_en: datetime,
        estado: EstadoTurno | None = None,
        puesto: str | None = None,
        actualizado_en: datetime | None = None,
        id: int | None = None,
    ) -> None:
        self._id = id
        self._codigo = codigo
        self._tipo = tipo
        self._secuencia = secuencia
        self._prioridad = int(prioridad)
        self._creado_en = creado_en
        self._actualizado_en = actualizado_en or creado_en
        self._estado: EstadoTurno = estado or Esperando()
        self._puesto = puesto

    # ----------------------------------------------------------- identidad
    @property
    def id(self) -> int | None:
        return self._id

    def asignar_id(self, turno_id: int) -> None:
        """Lo usa el repositorio al persistir el turno por primera vez."""
        if self._id is not None and self._id != turno_id:
            raise DatoInvalido(f"El turno {self._codigo} ya tiene id {self._id}.")
        self._id = turno_id

    # ------------------------------------------------------------ atributos
    @property
    def codigo(self) -> str:
        return self._codigo

    @property
    def tipo(self) -> str:
        return self._tipo

    @property
    def secuencia(self) -> int:
        return self._secuencia

    @property
    def prioridad(self) -> int:
        return self._prioridad

    @property
    def creado_en(self) -> datetime:
        return self._creado_en

    @property
    def actualizado_en(self) -> datetime:
        return self._actualizado_en

    @property
    def puesto(self) -> str | None:
        return self._puesto

    @property
    def estado(self) -> EstadoTurno:
        return self._estado

    # Preguntas que responde el estado (polimorfismo, no comparaciones).
    @property
    def en_espera(self) -> bool:
        return self._estado.en_espera

    @property
    def en_atencion(self) -> bool:
        return self._estado.en_atencion

    @property
    def es_final(self) -> bool:
        return self._estado.es_final

    # ---------------------------------------------- operaciones (delegadas)
    def llamar(self, puesto: str, ahora: datetime) -> None:
        puesto_limpio = puesto.strip()
        if not puesto_limpio:
            raise DatoInvalido("Debe indicar el puesto que llama el turno.")
        self._estado.llamar(self, puesto_limpio, ahora)

    def atender(self, ahora: datetime) -> None:
        self._estado.atender(self, ahora)

    def cancelar(self, ahora: datetime) -> None:
        self._estado.cancelar(self, ahora)

    # ------------------------------- colaboración exclusiva con los estados
    def _cambiar_estado(self, nuevo: EstadoTurno, ahora: datetime) -> None:
        self._estado = nuevo
        self._actualizado_en = ahora

    def _asignar_puesto(self, puesto: str) -> None:
        self._puesto = puesto

    def __repr__(self) -> str:
        return f"Turno(id={self._id!r}, codigo={self._codigo!r}, estado={self._estado.nombre})"
