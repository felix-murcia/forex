"""Temporalidad en la que se opera y la superior de la que sale el ADX del filtro lateral."""
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Temporalidad:
    nombre: str
    duracion: pd.Timedelta
    superior: str
    duracion_superior: pd.Timedelta


TEMPORALIDADES = {
    "H1": Temporalidad("H1", pd.Timedelta("1h"), "H4", pd.Timedelta("4h")),
    "H4": Temporalidad("H4", pd.Timedelta("4h"), "D1", pd.Timedelta("1D")),
}
