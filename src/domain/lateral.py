"""Mercado lateral: al menos `senales_min` de las seis señales de lateralidad se cumplen."""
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
    sma_periodo: int
    sma_pendiente_max_atr: float   # SMA plana: su cambio en `ventana_horas`, en ATR, no supera este valor
    senales_min: int   # señales de lateralidad (de 6) que bastan para declarar lateral


def es_lateral(h1: pd.DataFrame, adx_velas: Optional[float], p: ParametrosLateral) -> Optional[bool]:
    """`h1`: velas de operar (índice horario; high, low, close), la última la actual; `adx_velas`: su ADX.

    Devuelve None si falta algún dato: no se decide, y el filtro bloquea."""
    minimo = max(p.bollinger_periodo, p.macd_lenta + p.macd_senal, p.periodo_wilder + 1, p.sma_periodo)
    if adx_velas is None or adx_velas != adx_velas or len(h1) < minimo:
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
    sma = cierre.rolling(p.sma_periodo).mean()
    sma_anterior = sma[h1.index <= h1.index[-1] - pd.Timedelta(hours=p.ventana_horas)]
    if np.isnan(posicion) or sma_anterior.empty or np.isnan(sma_anterior.iloc[-1]):
        return None
    pendiente_sma = abs(float(sma.iloc[-1]) - float(sma_anterior.iloc[-1])) / rango
    desplazamiento = abs(ultimo - float(anterior.iloc[-1])) / rango
    senales = (
        adx_velas < p.adx_h4_tendencia_min,
        desplazamiento <= p.desplazamiento_max_atr,
        abs(posicion) <= p.bb_pos_max,
        rango / ultimo <= p.atr_pct_max,
        abs(histograma) < p.macd_hist_max,
        pendiente_sma <= p.sma_pendiente_max_atr,
    )
    return bool(sum(senales) >= p.senales_min)
