"""Patrón FACTORY METHOD + registro de fábricas.

Problema que resuelve: cada tipo de turno tiene su propio prefijo ("G", "P",
"C") y su propia prioridad. Si la creación se hiciera con
``if tipo == "GENERAL": ... elif tipo == "PREFERENCIAL": ...`` cada tipo nuevo
obligaría a modificar ese bloque. Con Factory Method cada tipo es una subclase
de ``CreadorTurno`` que decide cómo construir su turno, y el
``RegistroFabricas`` permite enchufar tipos nuevos sin modificar código
existente (principio abierto/cerrado).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import datetime
from typing import override

from turnos.domain.excepciones import DatoInvalido, TipoTurnoDesconocido, TipoTurnoDuplicado
from turnos.domain.turno import Prioridad, Turno


class CreadorTurno(ABC):
    """Creador abstracto.

    ``emitir`` es la operación del creador; ``crear_turno`` es el *factory
    method* que cada subclase implementa.
    """

    @property
    @abstractmethod
    def tipo(self) -> str:
        """Clave del tipo de turno, p. ej. ``"GENERAL"``."""

    @property
    @abstractmethod
    def prefijo(self) -> str:
        """Letra con la que empieza el código, p. ej. ``"G"``."""

    @property
    @abstractmethod
    def etiqueta(self) -> str:
        """Texto para mostrar al público, p. ej. ``"General"``."""

    descripcion: str = ""
    """Ayuda opcional que el kiosko muestra bajo la etiqueta."""

    @abstractmethod
    def crear_turno(self, codigo: str, secuencia: int, ahora: datetime) -> Turno:
        """Factory method: construye el turno concreto de este tipo."""

    def emitir(self, secuencia: int, ahora: datetime) -> Turno:
        if secuencia < 1:
            raise DatoInvalido("La secuencia de un turno empieza en 1.")
        return self.crear_turno(self.codigo_para(secuencia), secuencia, ahora)

    def codigo_para(self, secuencia: int) -> str:
        return f"{self.prefijo}-{secuencia:03d}"


class CreadorTurnoGeneral(CreadorTurno):
    tipo = "GENERAL"
    prefijo = "G"
    etiqueta = "General"
    descripcion = "Atención en orden de llegada"

    @override
    def crear_turno(self, codigo: str, secuencia: int, ahora: datetime) -> Turno:
        return Turno(
            codigo=codigo,
            tipo=self.tipo,
            secuencia=secuencia,
            prioridad=Prioridad.NORMAL,
            creado_en=ahora,
        )


class CreadorTurnoPreferencial(CreadorTurno):
    """Adultos mayores, embarazadas, personas con discapacidad."""

    tipo = "PREFERENCIAL"
    prefijo = "P"
    etiqueta = "Preferencial"
    descripcion = "Adultos mayores, embarazadas o personas con discapacidad"

    @override
    def crear_turno(self, codigo: str, secuencia: int, ahora: datetime) -> Turno:
        return Turno(
            codigo=codigo,
            tipo=self.tipo,
            secuencia=secuencia,
            prioridad=Prioridad.ALTA,
            creado_en=ahora,
        )


class CreadorTurnoCita(CreadorTurno):
    """Clientes que llegan con cita previa."""

    tipo = "CITA"
    prefijo = "C"
    etiqueta = "Con cita"
    descripcion = "Tengo una cita agendada"

    @override
    def crear_turno(self, codigo: str, secuencia: int, ahora: datetime) -> Turno:
        return Turno(
            codigo=codigo,
            tipo=self.tipo,
            secuencia=secuencia,
            prioridad=Prioridad.NORMAL,
            creado_en=ahora,
        )


class RegistroFabricas:
    """Catálogo de creadores indexado por tipo.

    Para agregar un tipo nuevo basta con escribir otra subclase de
    ``CreadorTurno`` y registrarla en el composition root; nada de este
    archivo cambia.
    """

    def __init__(self, creadores: Iterable[CreadorTurno] = ()) -> None:
        self._creadores: dict[str, CreadorTurno] = {}
        for creador in creadores:
            self.registrar(creador)

    def registrar(self, creador: CreadorTurno) -> None:
        clave = creador.tipo.upper()
        if clave in self._creadores:
            raise TipoTurnoDuplicado(f"Ya existe una fábrica para el tipo '{clave}'.")
        prefijos_usados = {c.prefijo for c in self._creadores.values()}
        if creador.prefijo in prefijos_usados:
            raise TipoTurnoDuplicado(f"El prefijo '{creador.prefijo}' ya está en uso.")
        self._creadores[clave] = creador

    def obtener(self, tipo: str) -> CreadorTurno:
        try:
            return self._creadores[tipo.strip().upper()]
        except KeyError:
            raise TipoTurnoDesconocido(tipo) from None

    def creadores(self) -> list[CreadorTurno]:
        return list(self._creadores.values())

    def __contains__(self, tipo: object) -> bool:
        return str(tipo).strip().upper() in self._creadores

    def __len__(self) -> int:
        return len(self._creadores)
