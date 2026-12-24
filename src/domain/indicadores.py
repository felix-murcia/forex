"""Indicadores únicos. Cada dato se calcula en un solo sitio; las series salen con NaN durante el calentamiento.
Las series de entrada (alto, bajo, cierre) pueden ser arrays de numpy o Series de pandas."""
from contextlib import contextmanager
from typing import Optional

import numpy as np


# Memoria de recursiones, solo dentro de `con_memoria` (la usa el probador). Entre dos consultas de la misma vela
# solo cambia la última (la que está en formación): se guarda la serie de las velas anteriores a la última y se
# añade un solo paso, con la misma aritmética. El resultado es idéntico al de calcularla entera. Fuera de
# `con_memoria` (la operativa) se calcula siempre entera.
_ACTIVA: Optional[dict] = None


@contextmanager
def con_memoria(memoria: dict):
    """Activa `memoria` (un dict que da quien llama y que vacía cuando cambian las velas cerradas)."""
    global _ACTIVA
    previa, _ACTIVA = _ACTIVA, memoria
    try:
        yield
    finally:
        _ACTIVA = previa


def _con_memoria(nombre: str, valores: np.ndarray, periodo: int, completa, paso) -> np.ndarray:
    valores = np.asarray(valores, dtype=float)
    if _ACTIVA is None or len(valores) < 2:
        return completa(valores, periodo)
    clave = (nombre, periodo, valores[:-1].tobytes())
    previa = _ACTIVA.get(clave)
    if previa is None:
        previa = completa(valores[:-1], periodo)
        _ACTIVA[clave] = previa
    if np.isnan(previa[-1]):   # sin semilla en las velas anteriores: se calcula entera
        return completa(valores, periodo)
    salida = np.empty(len(valores))
    salida[:-1] = previa
    salida[-1] = paso(float(previa[-1]), float(valores[-1]), periodo)
    return salida


def _wilder_completo(valores: np.ndarray, periodo: int) -> np.ndarray:
    salida = np.full(len(valores), np.nan)
    validos = np.flatnonzero(~np.isnan(valores))
    if len(validos) == 0 or validos[0] + periodo > len(valores):
        return salida
    fin = validos[0] + periodo - 1
    previo = float(valores[validos[0]:fin + 1].mean())
    serie = [previo]
    for valor in valores[fin + 1:].tolist():   # floats de Python: mismo resultado que numpy, mucho más rápido
        previo = _paso_wilder(previo, valor, periodo)
        serie.append(previo)
    salida[fin:] = serie
    return salida


def _paso_wilder(previo: float, valor: float, periodo: int) -> float:
    return previo + (valor - previo) / periodo


def wilder(valores: np.ndarray, periodo: int) -> np.ndarray:
    """Suavizado de Wilder: semilla = media de los primeros `periodo` valores válidos, luego alfa = 1/periodo."""
    return _con_memoria("wilder", valores, periodo, _wilder_completo, _paso_wilder)


def _rango_y_movimientos(alto, bajo, cierre):
    h, l, c = (np.asarray(x, dtype=float) for x in (alto, bajo, cierre))
    if _ACTIVA is None:
        return _rango_y_movimientos_calculo(h, l, c)
    clave = ("rango_y_movimientos", h.tobytes() + l.tobytes() + c.tobytes())   # lo piden ATR, DI y ADX
    if clave not in _ACTIVA:
        _ACTIVA[clave] = _rango_y_movimientos_calculo(h, l, c)
    return _ACTIVA[clave]


def _rango_y_movimientos_calculo(h: np.ndarray, l: np.ndarray, c: np.ndarray):
    rango, mas, menos = np.full(len(c), np.nan), np.full(len(c), np.nan), np.full(len(c), np.nan)
    rango[1:] = np.maximum.reduce([h[1:] - l[1:], abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])])
    arriba, abajo = h[1:] - h[:-1], l[:-1] - l[1:]
    mas[1:] = np.where((arriba > abajo) & (arriba > 0), arriba, 0.0)
    menos[1:] = np.where((abajo > arriba) & (abajo > 0), abajo, 0.0)
    return rango, mas, menos


def atr(alto, bajo, cierre, periodo: int) -> np.ndarray:
    """ATR de Wilder en unidades de precio."""
    return wilder(_rango_y_movimientos(alto, bajo, cierre)[0], periodo)


def direccion_di(alto, bajo, cierre, periodo: int) -> np.ndarray:
    """1 si +DI > -DI, -1 si -DI > +DI, 0 si empatan o no hay calentamiento (ambos DI comparten divisor)."""
    _, mas, menos = _rango_y_movimientos(alto, bajo, cierre)
    return np.sign(np.nan_to_num(wilder(mas, periodo) - wilder(menos, periodo))).astype(int)


def di(alto, bajo, cierre, periodo: int) -> tuple[np.ndarray, np.ndarray]:
    """+DI y -DI de Wilder en [0, 1]; NaN durante el calentamiento."""
    rango, mas, menos = _rango_y_movimientos(alto, bajo, cierre)
    media = wilder(rango, periodo)
    return wilder(mas, periodo) / media, wilder(menos, periodo) / media


def rsi(cierre, periodo: int) -> np.ndarray:
    """RSI de Wilder en [0, 1]. Sin movimiento (ni subidas ni bajadas) es un dato que falta: NaN."""
    delta = np.concatenate(([np.nan], np.diff(np.asarray(cierre, dtype=float))))
    ganancia, perdida = wilder(np.clip(delta, 0, None), periodo), wilder(np.clip(-delta, 0, None), periodo)
    total = ganancia + perdida
    salida = np.divide(ganancia, total, out=np.full(len(total), np.nan), where=total > 0)
    salida[np.isnan(total)] = np.nan
    return salida


def adx(alto, bajo, cierre, periodo: int) -> np.ndarray:
    """ADX de Wilder en [0, 1]: suavizado del DX = |+DI − −DI| / (+DI + −DI). Sin movimiento direccional (los dos DI
    a 0) el DX es 0: no hay tendencia. NaN durante el calentamiento."""
    mas, menos = di(alto, bajo, cierre, periodo)
    suma = mas + menos
    dx = np.divide(np.abs(mas - menos), suma, out=np.zeros(len(suma)), where=suma > 0)
    dx[np.isnan(suma)] = np.nan
    return wilder(dx, periodo)


def _ema_completa(valores: np.ndarray, periodo: int) -> np.ndarray:
    lista = valores.tolist()
    previo = lista[0]
    serie = [previo]
    for valor in lista[1:]:
        previo = _paso_ema(previo, valor, periodo)
        serie.append(previo)
    return np.array(serie)


def _paso_ema(previo: float, valor: float, periodo: int) -> float:
    return previo + 2.0 / (periodo + 1) * (valor - previo)


def ema(valores: np.ndarray, periodo: int) -> np.ndarray:
    """Media exponencial con alfa = 2 / (periodo + 1), sembrada con el primer valor."""
    return _con_memoria("ema", valores, periodo, _ema_completa, _paso_ema)


def macd_histograma(cierre, rapida: int, lenta: int, senal: int) -> np.ndarray:
    """Histograma del MACD en precio: (EMA rápida − EMA lenta) menos su EMA de `senal`."""
    macd = ema(cierre, rapida) - ema(cierre, lenta)
    return macd - ema(macd, senal)


def media_simple(valores, periodo: int, fin: int) -> Optional[float]:
    """Media de los `periodo` valores que acaban justo antes de `fin`; None si no hay tantos."""
    if fin < periodo:
        return None
    return float(np.asarray(valores, dtype=float)[fin - periodo:fin].mean())
