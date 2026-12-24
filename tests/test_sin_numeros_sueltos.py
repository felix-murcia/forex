"""Ningún valor a fuego: en el código solo pueden aparecer las constantes de las fórmulas."""
import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PERMITIDOS = {0, 1, 2, 100}


def numeros_sueltos(carpeta: Path) -> list[str]:
    fallos = []
    for archivo in sorted(carpeta.rglob("*.py")):
        for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float) and nodo.value not in PERMITIDOS:
                fallos.append(f"{archivo.name}:{nodo.lineno} {nodo.value}")
    return fallos


def test_el_detector_encuentra_un_numero_suelto(tmp_path):
    (tmp_path / "a.py").write_text("x = 14\ny = 100\n", encoding="utf-8")
    assert numeros_sueltos(tmp_path) == ["a.py:1 14"]


def test_el_codigo_no_tiene_numeros_sueltos():
    assert numeros_sueltos(RAIZ / "src") == []
