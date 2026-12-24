"""El dominio no conoce la aplicación ni la infraestructura; la aplicación no conoce la infraestructura."""
import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROHIBIDO = {
    "domain": {"application", "infrastructure"},
    "application": {"infrastructure"},
}


def importaciones_prohibidas(capa: str, carpeta: Path) -> list[str]:
    """Devuelve «archivo:línea importa X» por cada importación que cruza una frontera."""
    fallos = []
    for archivo in sorted(carpeta.rglob("*.py")):
        for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom):
                nombres = [nodo.module or ""]
            else:
                continue
            for nombre in nombres:
                partes = nombre.split(".")
                destino = partes[1] if partes[0] == "src" and len(partes) > 1 else partes[0]
                if destino in PROHIBIDO[capa]:
                    fallos.append(f"{archivo.name}:{nodo.lineno} importa {nombre}")
    return fallos


def test_existen_las_tres_capas():
    for capa in ("domain", "application", "infrastructure"):
        assert (RAIZ / "src" / capa).is_dir(), capa


def test_el_detector_encuentra_una_importacion_prohibida(tmp_path):
    (tmp_path / "a.py").write_text("from src.infrastructure import db\n", encoding="utf-8")
    assert importaciones_prohibidas("domain", tmp_path) == ["a.py:1 importa src.infrastructure"]


def test_el_detector_acepta_una_importacion_permitida(tmp_path):
    (tmp_path / "a.py").write_text("import math\nfrom src.domain import pip\n", encoding="utf-8")
    assert importaciones_prohibidas("application", tmp_path) == []


def test_el_dominio_no_importa_aplicacion_ni_infraestructura():
    assert importaciones_prohibidas("domain", RAIZ / "src" / "domain") == []


def test_la_aplicacion_no_importa_infraestructura():
    assert importaciones_prohibidas("application", RAIZ / "src" / "application") == []
