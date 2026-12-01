"""Pruebas de arquitectura: hacen cumplir las reglas de la arquitectura hexagonal.

- domain/ solo importa la librería estándar y a sí mismo.
- application/ solo importa la librería estándar, domain/ y a sí misma.
- En domain/ y application/ no hay if/elif, match, isinstance ni comparaciones
  con type() o con nombres de estado/tipo: esas decisiones van por polimorfismo.
"""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

PAQUETE = Path(__file__).resolve().parents[1] / "turnos"
STDLIB = sys.stdlib_module_names

# capa -> prefijos de módulos propios que puede importar
REGLAS_DE_DEPENDENCIA: dict[str, tuple[str, ...]] = {
    "domain": ("turnos.domain",),
    "application": ("turnos.domain", "turnos.application"),
}

NOMBRES_DE_ESTADO_O_TIPO = {"ESPERANDO", "LLAMADO", "ATENDIDO", "CANCELADO", "GENERAL", "PREFERENCIAL", "CITA"}


def archivos_de(capa: str) -> list[Path]:
    return sorted((PAQUETE / capa).rglob("*.py"))


def modulos_importados(archivo: Path) -> Iterator[str]:
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        match nodo:
            case ast.Import(names=alias):
                yield from (a.name for a in alias)
            case ast.ImportFrom(module=modulo, level=0):
                yield modulo or ""
            case ast.ImportFrom(module=modulo, level=nivel):
                yield "." * nivel + (modulo or "")  # imports relativos: no se permiten


CASOS_DEPENDENCIA = [
    pytest.param(capa, archivo, id=f"{capa}/{archivo.relative_to(PAQUETE / capa)}")
    for capa in REGLAS_DE_DEPENDENCIA
    for archivo in archivos_de(capa)
]


@pytest.mark.parametrize(("capa", "archivo"), CASOS_DEPENDENCIA)
def test_reglas_de_dependencia(capa: str, archivo: Path) -> None:
    permitidos = REGLAS_DE_DEPENDENCIA[capa]
    prohibidos = [
        modulo
        for modulo in modulos_importados(archivo)
        if modulo.split(".")[0] not in STDLIB and not modulo.startswith(permitidos)
    ]
    assert not prohibidos, f"{archivo.name} ({capa}) importa {prohibidos}"


def _es_llamada_a_type(nodo: ast.AST) -> bool:
    return isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id == "type"


def _es_nombre_de_estado(nodo: ast.AST) -> bool:
    return isinstance(nodo, ast.Constant) and nodo.value in NOMBRES_DE_ESTADO_O_TIPO


def infracciones_de_polimorfismo(archivo: Path) -> Iterator[str]:
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        match nodo:
            case ast.If(orelse=[ast.If()]):
                yield f"línea {nodo.lineno}: cadena if/elif"
            case ast.Match():
                yield f"línea {nodo.lineno}: match/case"
            case ast.Call(func=ast.Name(id="isinstance" | "issubclass")):
                yield f"línea {nodo.lineno}: isinstance/issubclass"
            case ast.Compare(left=izquierda, comparators=derecha):
                partes = [izquierda, *derecha]
                if any(_es_llamada_a_type(p) or _es_nombre_de_estado(p) for p in partes):
                    yield f"línea {nodo.lineno}: comparación sobre tipo o estado"


CASOS_POLIMORFISMO = [
    pytest.param(archivo, id=str(archivo.relative_to(PAQUETE)))
    for capa in REGLAS_DE_DEPENDENCIA
    for archivo in archivos_de(capa)
]


@pytest.mark.parametrize("archivo", CASOS_POLIMORFISMO)
def test_sin_condicionales_sobre_tipo_o_estado(archivo: Path) -> None:
    infracciones = list(infracciones_de_polimorfismo(archivo))
    assert not infracciones, f"{archivo.name}: {infracciones}"


def test_el_detector_de_condicionales_funciona(tmp_path: Path) -> None:
    """La prueba anterior solo vale si el detector de verdad encuentra infracciones."""
    malo = tmp_path / "malo.py"
    malo.write_text(
        "def f(t):\n"
        "    if t.estado == 'ESPERANDO':\n"
        "        return 1\n"
        "    elif isinstance(t, int):\n"
        "        return 2\n"
        "    return type(t) is str\n",
        encoding="utf-8",
    )
    assert len(list(infracciones_de_polimorfismo(malo))) == 4
