"""Excepciones de dominio.

Expresan violaciones de reglas de negocio. No saben nada de HTTP ni de bases de
datos: es la capa de infraestructura la que decide cómo traducirlas (p. ej. a un
código 409 o 404).
"""


class ErrorDominio(Exception):
    """Raíz de todos los errores de negocio de Turnos en vivo."""


class DatoInvalido(ErrorDominio):
    """Un valor de entrada no cumple las reglas del dominio."""


class TransicionInvalida(ErrorDominio):
    """Se pidió un cambio de estado que el ciclo de vida del turno no permite."""

    def __init__(self, estado: str, accion: str) -> None:
        super().__init__(f"No se puede {accion} un turno en estado {estado}.")
        self.estado = estado
        self.accion = accion


class EstadoDesconocido(ErrorDominio):
    """Se intentó reconstruir un turno con un nombre de estado que no existe."""

    def __init__(self, nombre: str) -> None:
        super().__init__(f"Estado de turno desconocido: '{nombre}'.")
        self.nombre = nombre


class TipoTurnoDesconocido(ErrorDominio):
    """No hay ninguna fábrica registrada para el tipo de turno pedido."""

    def __init__(self, tipo: str) -> None:
        super().__init__(f"No existe el tipo de turno '{tipo}'.")
        self.tipo = tipo


class TipoTurnoDuplicado(ErrorDominio):
    """Se intentó registrar dos fábricas con el mismo tipo o el mismo prefijo."""


class TurnoNoEncontrado(ErrorDominio):
    """No existe un turno con el identificador indicado."""

    def __init__(self, turno_id: int) -> None:
        super().__init__(f"No existe el turno con id {turno_id}.")
        self.turno_id = turno_id


class ColaVacia(ErrorDominio):
    """Se pidió el siguiente turno pero no hay nadie esperando."""

    def __init__(self) -> None:
        super().__init__("No hay turnos en espera.")
