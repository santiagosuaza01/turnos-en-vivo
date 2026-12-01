"""PUERTOS de la arquitectura hexagonal.

Son interfaces (clases abstractas) que el núcleo define y que la
infraestructura implementa. El dominio y la aplicación dependen de estas
abstracciones, nunca de SQLite ni de WebSocket (inversión de dependencias).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from turnos.domain.eventos import EventoTurno
from turnos.domain.turno import Turno


class TurnoRepository(ABC):
    """Puerto de salida para persistir turnos."""

    @abstractmethod
    def guardar(self, turno: Turno) -> Turno:
        """Inserta el turno si no tiene id (y se lo asigna) o lo actualiza si ya existe."""

    @abstractmethod
    def obtener(self, turno_id: int) -> Turno:
        """Devuelve el turno o lanza ``TurnoNoEncontrado``."""

    @abstractmethod
    def listar_activos(self) -> list[Turno]:
        """Turnos en estados no finales, en orden de creación."""

    @abstractmethod
    def siguiente_secuencia(self, tipo: str, fecha: date) -> int:
        """Siguiente consecutivo del tipo para ese día (la numeración se reinicia a diario)."""


class Notificador(ABC):
    """Puerto de salida del patrón OBSERVER.

    Los casos de uso (el *sujeto*) llaman a ``notificar`` después de cada cambio;
    los adaptadores concretos (*observadores*) deciden qué hacer con el evento:
    difundirlo por WebSocket, escribirlo en un log, etc.
    """

    @abstractmethod
    def notificar(self, evento: EventoTurno) -> None: ...
