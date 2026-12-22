"""Swings (fractales confirmados) y niveles de precio cercanos, sin mirada al futuro."""
import numpy as np


def swings(alto, bajo, lado: int) -> tuple[np.ndarray, np.ndarray]:
    """Un swing alto (bajo) supera estrictamente a `lado` velas a cada lado; necesita las de ambos lados."""
    alto, bajo = np.asarray(alto, dtype=float), np.asarray(bajo, dtype=float)
    n = len(alto)
    altos, bajos = np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)
    for i in range(lado, n - lado):
        vecinos = np.r_[np.arange(i - lado, i), np.arange(i + 1, i + lado + 1)]
        altos[i] = bool((alto[i] > alto[vecinos]).all())
        bajos[i] = bool((bajo[i] < bajo[vecinos]).all())
    return altos, bajos


def swings_cercanos(alto, bajo, hacia_arriba: bool, precio: float, banda: float,
                    lado: int, ventana: int, max_candidatos: int) -> list[float]:
    """Niveles de swing del lado pedido, a `banda` o más del precio, del más cercano al más lejano."""
    alto, bajo = np.asarray(alto, dtype=float), np.asarray(bajo, dtype=float)
    altos, bajos = swings(alto, bajo, lado)
    serie, marca = (alto, altos) if hacia_arriba else (bajo, bajos)
    desde = max(len(serie) - lado - ventana, 0)   # la ventana cuenta posiciones que ya pueden ser swing
    signo = 1 if hacia_arriba else -1
    distancias = [((nivel - precio) * signo, float(nivel))
                  for nivel in serie[desde:][marca[desde:]]]
    validas = sorted(par for par in distancias if par[0] > 0 and par[0] >= banda)
    return [nivel for _, nivel in validas[:max_candidatos]]
