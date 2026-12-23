"""Temporalidad en la que se opera."""
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Temporalidad:
    nombre: str
    duracion: pd.Timedelta


TEMPORALIDADES = {
    "H1": Temporalidad("H1", pd.Timedelta("1h")),
    "H4": Temporalidad("H4", pd.Timedelta("4h")),
}


def velas_cerradas(indice: pd.DatetimeIndex, ahora: pd.Timestamp, duracion: pd.Timedelta) -> int:
    """Cuántas de las velas (índice = su apertura, ordenado) han cerrado en `ahora`."""
    return int(indice.searchsorted(ahora - duracion, side="right"))
