"""Entrada en contra de la ruptura en H4: si la vela H4 que acaba de cerrar (de las que abren a una de `horas`, hora
del bróker) cierra por encima del máximo de las `velas` anteriores, venta; por debajo del mínimo, compra. Solo la
primera vela que rompe. Se decide con las velas cerradas; la de formación no cuenta."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.domain.temporalidad import TEMPORALIDADES

H4 = TEMPORALIDADES["H4"].duracion


@dataclass(frozen=True)
class ParametrosRuptura:
    velas: int                 # la ruptura es contra el máximo o el mínimo de estas velas H4 anteriores
    horas: tuple               # horas de apertura (bróker) de las velas H4 cuya ruptura cuenta
    entrada_min: int           # minutos tras el cierre de esa vela en los que se puede entrar
    sl_atr: float              # SL a estas veces el ATR de H4
    tp_atr: float              # TP a estas veces el ATR de H4


def _apertura_ultima_cerrada(ahora: pd.Timestamp) -> pd.Timestamp:
    return ahora.floor(H4) - H4


def en_ventana(ahora: pd.Timestamp, p: ParametrosRuptura) -> bool:
    """Si `ahora` cae en los `entrada_min` minutos tras el cierre de una vela H4 que abrió a una de `horas`."""
    cierre = ahora.floor(H4)
    return (cierre - H4).hour in p.horas and ahora - cierre < pd.Timedelta(minutes=p.entrada_min)


def _rompe(v: pd.DataFrame, fin: int, velas: int) -> int:
    """1 si la vela `fin` cierra por encima del máximo de las `velas` anteriores, -1 si por debajo del mínimo."""
    previas, cierre = v.iloc[fin - velas:fin], float(v["close"].iloc[fin])
    return int(cierre > float(previas["high"].max())) - int(cierre < float(previas["low"].min()))


def cerradas(h4: pd.DataFrame, ahora: pd.Timestamp) -> pd.DataFrame:
    """Velas H4 ya cerradas en `ahora` (la de formación fuera)."""
    return h4[h4.index + H4 <= ahora]


def direccion_contra_ruptura(h4: pd.DataFrame, ahora: pd.Timestamp, p: ParametrosRuptura) -> Optional[int]:
    """-1 (venta) si la última vela H4 cerrada rompe al alza, 1 (compra) si a la baja, 0 si no rompe o ya rompía la
    anterior. None si falta la vela que acaba de cerrar o no hay velas suficientes."""
    v = cerradas(h4, ahora)
    if len(v) < p.velas + 2 or v.index[-1] != _apertura_ultima_cerrada(ahora):
        return None
    ultima = _rompe(v, len(v) - 1, p.velas)
    if ultima == _rompe(v, len(v) - 2, p.velas):
        return 0
    return -ultima
