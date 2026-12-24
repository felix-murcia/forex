"""Límites de Clean Code para cada función de src/: complejidad ciclomática, líneas y argumentos.

EXCEPCIONES es deuda con fase de salida en docs/PLAN_REFACTOR_CLEAN_CODE.md: solo puede encoger. Una excepción que
ya no hace falta también falla, para que se quite de la lista."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
LIMITES = {"complejidad": 6, "lineas": 25, "argumentos": 5}
RAMAS = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.match_case)
FUNCIONES = (ast.FunctionDef, ast.AsyncFunctionDef)

EXCEPCIONES = {   # (archivo, función, medida): fase del plan que la quita
    ("application/probador.py", "_decidir", "complejidad"): 2,
    ("application/probador.py", "_decidir", "lineas"): 2,
    ("application/probador.py", "__init__", "argumentos"): 3,
    ("application/probador.py", "a_orden", "argumentos"): 3,
    ("application/probador.py", "probar_puntos", "argumentos"): 3,
    ("application/puertos.py", "registrar_orden", "argumentos"): 3,
    ("domain/niveles.py", "nivel_mas_cercano", "argumentos"): 3,
    ("domain/riesgo.py", "_con_dinero", "argumentos"): 3,
    ("domain/riesgo.py", "preparar", "argumentos"): 3,
    ("domain/riesgo.py", "preparar_atr", "argumentos"): 3,
    ("domain/simulador.py", "simular_puntos", "argumentos"): 3,
    ("infrastructure/cli/probar.py", "ejecutar", "argumentos"): 3,
    ("infrastructure/cli/probar.py", "ejecutar", "lineas"): 3,
    ("infrastructure/repositorio_postgres.py", "registrar_orden", "argumentos"): 3,
    ("application/ciclo.py", "_mercado", "argumentos"): 4,
    ("application/ciclo.py", "_responder", "argumentos"): 4,
    ("application/ciclo.py", "_ruptura", "argumentos"): 4,
    ("application/ciclo.py", "ciclo", "argumentos"): 4,
    ("application/ciclo.py", "ciclo", "complejidad"): 4,
    ("application/ciclo.py", "ciclo", "lineas"): 4,
    ("application/ciclo.py", "estado_cuenta", "argumentos"): 4,
    ("infrastructure/api/app.py", "crear_app", "argumentos"): 4,
    ("application/ordenes.py", "_rechazo_de_solicitud", "complejidad"): 5,
    ("application/ordenes.py", "registrar_cierre", "complejidad"): 5,
    ("application/ordenes.py", "registrar_cierre", "lineas"): 5,
    ("domain/cuenta.py", "motivos_cuenta", "complejidad"): 5,
    ("domain/niveles.py", "nivel_mas_cercano", "complejidad"): 5,
    ("domain/riesgo.py", "_con_dinero", "complejidad"): 5,
    ("domain/simulador.py", "_bloque", "complejidad"): 5,
    ("domain/simulador.py", "_resolver", "argumentos"): 5,
    ("domain/simulador.py", "_resolver", "complejidad"): 5,
    ("domain/simulador.py", "simular_puntos", "complejidad"): 5,
    ("domain/simulador.py", "simular_puntos", "lineas"): 5,
    ("domain/vela_parcial.py", "puntos_intra", "complejidad"): 5,
    ("infrastructure/api/app.py", "crear_app", "lineas"): 5,
    ("infrastructure/config.py", "_horas", "complejidad"): 6,
    ("infrastructure/config.py", "_pares", "complejidad"): 6,
    ("infrastructure/config.py", "cargar", "lineas"): 6,
}


def _cuerpo(funcion):
    """Los nodos de la función sin los de las funciones anidadas, que se miden aparte."""
    pendientes = list(ast.iter_child_nodes(funcion))
    while pendientes:
        nodo = pendientes.pop()
        if isinstance(nodo, FUNCIONES):
            continue
        yield nodo
        pendientes.extend(ast.iter_child_nodes(nodo))


def _complejidad(funcion) -> int:
    total = 1
    for nodo in _cuerpo(funcion):
        total += isinstance(nodo, RAMAS) + isinstance(nodo, ast.comprehension) * (1 + len(getattr(nodo, "ifs", [])))
        total += len(nodo.values) - 1 if isinstance(nodo, ast.BoolOp) else 0
    return total


def _argumentos(funcion) -> int:
    a = funcion.args
    nombres = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + [x.arg for x in (a.vararg, a.kwarg) if x]
    return len([n for n in nombres if n not in ("self", "cls")])


def medidas() -> dict:
    """(archivo, función, medida) -> valor, para cada medida que supera su límite."""
    excesos = {}
    for archivo in sorted(SRC.rglob("*.py")):
        nombre = archivo.relative_to(SRC).as_posix()
        for f in (n for n in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))) if isinstance(n, FUNCIONES)):
            valores = {"complejidad": _complejidad(f), "lineas": f.end_lineno - f.lineno + 1,
                       "argumentos": _argumentos(f)}
            excesos.update({(nombre, f.name, m): v for m, v in valores.items() if v > LIMITES[m]})
    return excesos


def test_ninguna_funcion_supera_los_limites():
    nuevos = {k: v for k, v in medidas().items() if k not in EXCEPCIONES}
    assert nuevos == {}


def test_las_excepciones_siguen_haciendo_falta():
    sobran = set(EXCEPCIONES) - set(medidas())
    assert sobran == set()


def test_la_medida_cuenta_ramas_y_operadores():
    f = ast.parse("def f(a, b, *, c):\n    if a and b or c:\n        return [x for x in a if x]\n    return 1 if b else 2")
    funcion = f.body[0]
    assert _complejidad(funcion) == 1 + 1 + 2 + 2 + 1 and _argumentos(funcion) == 3
