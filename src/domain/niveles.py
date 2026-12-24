"""Swings (fractales confirmados) y niveles de precio cercanos, sin mirada al futuro."""
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass(frozen=True)
class Niveles:
    """De dónde salen el stop y el objetivo: las velas y su ATR (en precio)."""
    atr: float
    alto: object               # array o Series de máximos
    bajo: object               # array o Series de mínimos


@dataclass(frozen=True)
class Busqueda:
    banda: float               # distancia mínima del nivel al precio, en precio
    lado: int                  # velas a cada lado de un swing
    ventana: int               # velas hacia atrás en las que se busca


def swings(alto, bajo, lado: int) -> tuple[np.ndarray, np.ndarray]:
    """Un swing alto (bajo) supera estrictamente a `lado` velas a cada lado; necesita las de ambos lados."""
    alto, bajo = np.asarray(alto, dtype=float), np.asarray(bajo, dtype=float)
    n = len(alto)
    altos, bajos = np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)
    if n <= 2 * lado:
        return altos, bajos
    centro_alto, centro_bajo = alto[lado:n - lado], bajo[lado:n - lado]
    es_alto, es_bajo = np.ones(n - 2 * lado, dtype=bool), np.ones(n - 2 * lado, dtype=bool)
    for k in range(1, lado + 1):
        for vecino in (slice(lado - k, n - lado - k), slice(lado + k, n - lado + k)):
            es_alto &= centro_alto > alto[vecino]
            es_bajo &= centro_bajo < bajo[vecino]
    altos[lado:n - lado], bajos[lado:n - lado] = es_alto, es_bajo
    return altos, bajos


def nivel_mas_cercano(n: Niveles, hacia_arriba: bool, precio: float, b: Busqueda) -> Optional[float]:
    """Swing del lado pedido (alto por encima o bajo por debajo) más cercano al precio y a `b.banda` o más; None si no
    hay ninguno en la ventana."""
    alto, bajo = np.asarray(n.alto, dtype=float), np.asarray(n.bajo, dtype=float)
    lado, ventana, banda = b.lado, b.ventana, b.banda
    altos, bajos = swings(alto, bajo, lado)
    serie, marca, signo = (alto, altos, 1) if hacia_arriba else (bajo, bajos, -1)
    desde = max(len(serie) - lado - ventana, 0)   # la ventana cuenta posiciones que ya pueden ser swing
    return _mas_cercano([((nivel - precio) * signo, float(nivel)) for nivel in serie[desde:][marca[desde:]]], banda)


def _cumple(distancia: float, banda: float) -> bool:
    return distancia > 0 and distancia >= banda


def _mas_cercano(distancias: list[tuple[float, float]], banda: float) -> Optional[float]:
    """El nivel de menor distancia (en el sentido pedido) que está a `banda` o más; None si no hay ninguno."""
    validas = sorted(par for par in distancias if _cumple(par[0], banda))
    return validas[0][1] if validas else None
