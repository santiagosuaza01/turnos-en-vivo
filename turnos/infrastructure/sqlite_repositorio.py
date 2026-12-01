"""Adaptador de persistencia: implementa el puerto ``TurnoRepository`` con SQLite."""

from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path
from typing import override

from turnos.domain import (
    Turno,
    TurnoNoEncontrado,
    TurnoRepository,
    estado_desde_nombre,
    nombres_estados_activos,
)

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS turnos (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo         TEXT    NOT NULL,
    tipo           TEXT    NOT NULL,
    secuencia      INTEGER NOT NULL,
    prioridad      INTEGER NOT NULL,
    estado         TEXT    NOT NULL,
    puesto         TEXT,
    fecha          TEXT    NOT NULL,  -- AAAA-MM-DD: la numeración se reinicia cada día
    creado_en      TEXT    NOT NULL,  -- ISO 8601
    actualizado_en TEXT    NOT NULL,
    UNIQUE (tipo, fecha, secuencia)
);
CREATE INDEX IF NOT EXISTS ix_turnos_estado ON turnos (estado);
"""

_COLUMNAS = "id, codigo, tipo, secuencia, prioridad, estado, puesto, creado_en, actualizado_en"


class SQLiteTurnoRepository(TurnoRepository):
    """Repositorio SQLite.

    Usa una sola conexión compartida protegida con un candado, porque FastAPI
    atiende las rutas síncronas en varios hilos. Acepta ``":memory:"`` para pruebas.
    """

    def __init__(self, ruta: str | Path = "turnos.db") -> None:
        self._conexion = sqlite3.connect(str(ruta), check_same_thread=False)
        self._conexion.row_factory = sqlite3.Row
        self._candado = threading.Lock()
        with self._candado, self._conexion:
            self._conexion.executescript(_ESQUEMA)

    @override
    def guardar(self, turno: Turno) -> Turno:
        with self._candado, self._conexion:
            if turno.id is None:
                self._insertar(turno)
            else:
                self._actualizar(turno)
        return turno

    def _insertar(self, turno: Turno) -> None:
        cursor = self._conexion.execute(
            "INSERT INTO turnos (codigo, tipo, secuencia, prioridad, estado, puesto, fecha, creado_en, actualizado_en)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                turno.codigo,
                turno.tipo,
                turno.secuencia,
                turno.prioridad,
                turno.estado.nombre,
                turno.puesto,
                turno.creado_en.date().isoformat(),
                turno.creado_en.isoformat(),
                turno.actualizado_en.isoformat(),
            ),
        )
        turno.asignar_id(int(cursor.lastrowid))  # type: ignore[arg-type]

    def _actualizar(self, turno: Turno) -> None:
        # Solo cambian estado, puesto y fecha de actualización; el resto es inmutable.
        cursor = self._conexion.execute(
            "UPDATE turnos SET estado = ?, puesto = ?, actualizado_en = ? WHERE id = ?",
            (turno.estado.nombre, turno.puesto, turno.actualizado_en.isoformat(), turno.id),
        )
        if cursor.rowcount == 0:
            raise TurnoNoEncontrado(turno.id)  # type: ignore[arg-type]

    @override
    def obtener(self, turno_id: int) -> Turno:
        with self._candado:
            fila = self._conexion.execute(f"SELECT {_COLUMNAS} FROM turnos WHERE id = ?", (turno_id,)).fetchone()
        if fila is None:
            raise TurnoNoEncontrado(turno_id)
        return _a_turno(fila)

    @override
    def listar_activos(self) -> list[Turno]:
        activos = nombres_estados_activos()
        marcadores = ", ".join("?" * len(activos))
        with self._candado:
            filas = self._conexion.execute(
                f"SELECT {_COLUMNAS} FROM turnos WHERE estado IN ({marcadores}) ORDER BY id", activos
            ).fetchall()
        return [_a_turno(fila) for fila in filas]

    @override
    def siguiente_secuencia(self, tipo: str, fecha: date) -> int:
        with self._candado:
            (ultima,) = self._conexion.execute(
                "SELECT COALESCE(MAX(secuencia), 0) FROM turnos WHERE tipo = ? AND fecha = ?",
                (tipo, fecha.isoformat()),
            ).fetchone()
        return int(ultima) + 1

    def cerrar(self) -> None:
        with self._candado:
            self._conexion.close()


def _a_turno(fila: sqlite3.Row) -> Turno:
    """Mapea una fila a la entidad (el estado se reconstruye con la tabla del dominio)."""
    return Turno(
        id=fila["id"],
        codigo=fila["codigo"],
        tipo=fila["tipo"],
        secuencia=fila["secuencia"],
        prioridad=fila["prioridad"],
        estado=estado_desde_nombre(fila["estado"]),
        puesto=fila["puesto"],
        creado_en=datetime.fromisoformat(fila["creado_en"]),
        actualizado_en=datetime.fromisoformat(fila["actualizado_en"]),
    )
