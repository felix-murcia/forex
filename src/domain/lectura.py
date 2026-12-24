"""Lectura: la foto de los indicadores de la última vela, calculada una sola vez por decisión.
Cada dato es un float, o None si falta (calentamiento o ATR nulo): nunca se rellena."""
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from src.domain.indicadores import adx, atr, di, ema, macd_histograma, media_simple, rsi


@dataclass(frozen=True)
class ParametrosLectura:
    periodo_wilder: int
    ema_periodo: int
    macd_rapida: int
    macd_lenta: int
    macd_senal: int
    sma_periodo: int
    ventana_horas: int   # las referencias son las de la última vela de hace `ventana_horas` o más


@dataclass(frozen=True)
class Lectura:
    cierre: float
    atr: Optional[float]
    mas_di: Optional[float]
    menos_di: Optional[float]
    ema: float
    macd_hist: Optional[float]          # en precio
    sma: Optional[float]
    sma_referencia: Optional[float]     # la SMA de hace `ventana_horas`
    cierre_referencia: Optional[float]  # el cierre de hace `ventana_horas`
    mas_di_cerrada: Optional[float]     # +DI de la vela anterior a la última (la última cerrada)
    menos_di_cerrada: Optional[float]
    adx: Optional[float]                # de 0 a 1, con la vela en formación
    rsi: Optional[float]                # de 0 a 1, con la vela en formación


def _dato(valor) -> Optional[float]:
    valor = float(valor)
    return None if np.isnan(valor) else valor


def _positivo(valor) -> Optional[float]:
    valor = _dato(valor)
    return valor if valor is not None and valor > 0 else None


def _macd(cierre: np.ndarray, p: ParametrosLectura) -> Optional[float]:
    if len(cierre) < p.macd_lenta + p.macd_senal:
        return None
    return float(macd_histograma(cierre, p.macd_rapida, p.macd_lenta, p.macd_senal)[-1])


def _inicio_ventana(indice: pd.DatetimeIndex, horas: int) -> int:
    """Cuántas velas son de hace `horas` o más: la última de ellas es la referencia."""
    return int(indice.searchsorted(indice[-1] - pd.Timedelta(hours=horas), side="right"))


def _penultimo(valores: np.ndarray) -> Optional[float]:
    return _dato(valores[-2]) if len(valores) > 1 else None


def leer(velas: pd.DataFrame, p: ParametrosLectura) -> Lectura:
    """`velas`: high, low, close con índice horario; la última es la actual (puede estar en formación)."""
    alto, bajo, cierre = (velas[k].to_numpy(float) for k in ("high", "low", "close"))
    k = _inicio_ventana(velas.index, p.ventana_horas)
    mas, menos = di(alto, bajo, cierre, p.periodo_wilder)
    return Lectura(
        cierre=float(cierre[-1]), atr=_positivo(atr(alto, bajo, cierre, p.periodo_wilder)[-1]),
        mas_di=_dato(mas[-1]), menos_di=_dato(menos[-1]), ema=float(ema(cierre, p.ema_periodo)[-1]),
        macd_hist=_macd(cierre, p), sma=media_simple(cierre, p.sma_periodo, len(cierre)),
        sma_referencia=media_simple(cierre, p.sma_periodo, k),
        cierre_referencia=float(cierre[k - 1]) if k > 0 else None,
        mas_di_cerrada=_penultimo(mas), menos_di_cerrada=_penultimo(menos),
        adx=_dato(adx(alto, bajo, cierre, p.periodo_wilder)[-1]), rsi=_dato(rsi(cierre, p.periodo_wilder)[-1]))
