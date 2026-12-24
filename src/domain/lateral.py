"""Mercado lateral: al menos `senales_min` de las tres señales de lateralidad se cumplen."""
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from src.domain.indicadores import atr, ema


@dataclass(frozen=True)
class ParametrosLateral:
    periodo_wilder: int
    ventana_horas: int
    desplazamiento_max_atr: float
    macd_rapida: int
    macd_lenta: int
    macd_senal: int
    macd_hist_max_atr: float   # MACD plano: |histograma| / ATR por debajo de este valor
    sma_periodo: int
    sma_pendiente_max_atr: float   # SMA plana: su cambio en `ventana_horas`, en ATR, no supera este valor
    senales_min: int   # señales de lateralidad (de 3) que bastan para declarar lateral


def es_lateral(h1: pd.DataFrame, p: ParametrosLateral) -> Optional[bool]:
    """`h1`: velas de operar (índice horario; high, low, close), la última la actual.

    Devuelve None si falta algún dato: no se decide, y el filtro bloquea."""
    minimo = max(p.macd_lenta + p.macd_senal, p.periodo_wilder + 1, p.sma_periodo)
    if len(h1) < minimo:
        return None
    c = h1["close"].to_numpy(float)
    ultimo, rango = float(c[-1]), float(atr(h1["high"].to_numpy(float), h1["low"].to_numpy(float), c, p.periodo_wilder)[-1])
    # k = velas de hace `ventana_horas` o más; la última de ellas es la referencia del desplazamiento y de la SMA
    k = int(h1.index.searchsorted(h1.index[-1] - pd.Timedelta(hours=p.ventana_horas), side="right"))
    if k == 0 or np.isnan(rango) or rango <= 0:
        return None
    macd = ema(c, p.macd_rapida) - ema(c, p.macd_lenta)
    histograma = float((macd - ema(macd, p.macd_senal))[-1]) / rango
    if k < p.sma_periodo:
        return None
    pendiente_sma = abs(float(c[-p.sma_periodo:].mean()) - float(c[k - p.sma_periodo:k].mean())) / rango
    desplazamiento = abs(ultimo - float(c[k - 1])) / rango
    senales = (
        desplazamiento <= p.desplazamiento_max_atr,
        abs(histograma) < p.macd_hist_max_atr,
        pendiente_sma <= p.sma_pendiente_max_atr,
    )
    return bool(sum(senales) >= p.senales_min)
