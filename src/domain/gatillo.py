"""Gatillo: quién da la dirección. 1 compra, -1 venta, 0 sin señal. Los filtros deciden después si se abre."""
import numpy as np
import pandas as pd

from src.domain.indicadores import di, direccion_di


def direccion_gatillo(h1: pd.DataFrame, periodo_wilder: int, ventana_velas: int, separacion_min: float) -> int:
    """Compra (venta) si +DI cruzó por encima (por debajo) de -DI en una de las últimas `ventana_velas` velas, la
    actual incluida, sigue así y el DI dominante supera al contrario en más de `separacion_min` en la última vela.
    `h1` lleva high, low, close."""
    alto, bajo, cierre = (h1[k].to_numpy(float) for k in ("high", "low", "close"))
    estado = direccion_di(alto, bajo, cierre, periodo_wilder)
    actual = int(estado[-1])
    if actual == 0:
        return 0
    antes = np.flatnonzero(estado[:-1][::-1] != actual)   # velas previas en el mismo estado hasta el cambio
    if len(antes) == 0 or antes[0] >= ventana_velas or estado[-2 - antes[0]] != -actual:
        return 0
    mas, menos = di(alto, bajo, cierre, periodo_wilder)
    return actual if actual * (mas[-1] - menos[-1]) > separacion_min else 0
