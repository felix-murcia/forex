"""Mercado lateral: el precio no ha ido a ninguna parte y ningún indicador ve estructura."""
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from src.domain.indicadores import atr


@dataclass(frozen=True)
class ParametrosLateral:
    periodo_wilder: int
    ventana_horas: int
    desplazamiento_max_atr: float
    adx_h4_tendencia_min: float
    bollinger_periodo: int
    bollinger_desviaciones: float
    bb_pos_max: float
    atr_pct_max: float
    macd_rapida: int
    macd_lenta: int
    macd_senal: int
    macd_hist_max: float


def es_lateral(h1: pd.DataFrame, adx_h4: Optional[float], p: ParametrosLateral) -> Optional[bool]:
    """`h1`: velas con índice horario y columnas high, low, close; la última es la actual.

    Devuelve None si falta algún dato: no se decide, y el filtro bloquea."""
    minimo = max(p.bollinger_periodo, p.macd_lenta + p.macd_senal, p.periodo_wilder + 1)
    if adx_h4 is None or len(h1) < minimo:
        return None
    cierre = h1["close"]
    ultimo, rango = float(cierre.iloc[-1]), float(atr(h1["high"], h1["low"], cierre, p.periodo_wilder)[-1])
    anterior = cierre[h1.index <= h1.index[-1] - pd.Timedelta(hours=p.ventana_horas)]
    if anterior.empty or np.isnan(rango) or rango <= 0:
        return None
    media = cierre.rolling(p.bollinger_periodo).mean()
    sigma = cierre.rolling(p.bollinger_periodo).std()
    posicion = (ultimo - media.iloc[-1]) / (p.bollinger_desviaciones * sigma.iloc[-1])
    macd = cierre.ewm(span=p.macd_rapida, adjust=False).mean() - cierre.ewm(span=p.macd_lenta, adjust=False).mean()
    histograma = (macd - macd.ewm(span=p.macd_senal, adjust=False).mean()).iloc[-1] / ultimo
    if np.isnan(posicion):
        return None
    desplazamiento = abs(ultimo - float(anterior.iloc[-1])) / rango
    return bool(
        adx_h4 < p.adx_h4_tendencia_min
        and desplazamiento <= p.desplazamiento_max_atr
        and abs(posicion) <= p.bb_pos_max
        and rango / ultimo <= p.atr_pct_max
        and abs(histograma) < p.macd_hist_max
    )
