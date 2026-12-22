"""Indicadores únicos. Cada dato se calcula en un solo sitio; las series salen con NaN durante el calentamiento."""
import numpy as np
import pandas as pd


def wilder(valores: np.ndarray, periodo: int) -> np.ndarray:
    """Suavizado de Wilder: semilla = media de los primeros `periodo` valores válidos, luego alfa = 1/periodo."""
    salida = np.full(len(valores), np.nan)
    validos = np.flatnonzero(~np.isnan(valores))
    if len(validos) == 0 or validos[0] + periodo > len(valores):
        return salida
    fin = validos[0] + periodo - 1
    salida[fin] = valores[validos[0]:fin + 1].mean()
    for i in range(fin + 1, len(valores)):
        salida[i] = salida[i - 1] + (valores[i] - salida[i - 1]) / periodo
    return salida


def _rango_y_movimientos(alto: pd.Series, bajo: pd.Series, cierre: pd.Series):
    h, l, c = alto.to_numpy(float), bajo.to_numpy(float), cierre.to_numpy(float)
    rango, mas, menos = np.full(len(c), np.nan), np.full(len(c), np.nan), np.full(len(c), np.nan)
    rango[1:] = np.maximum.reduce([h[1:] - l[1:], abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])])
    arriba, abajo = h[1:] - h[:-1], l[:-1] - l[1:]
    mas[1:] = np.where((arriba > abajo) & (arriba > 0), arriba, 0.0)
    menos[1:] = np.where((abajo > arriba) & (abajo > 0), abajo, 0.0)
    return rango, mas, menos


def atr(alto: pd.Series, bajo: pd.Series, cierre: pd.Series, periodo: int) -> np.ndarray:
    """ATR de Wilder en unidades de precio."""
    return wilder(_rango_y_movimientos(alto, bajo, cierre)[0], periodo)


def direccion_di(alto: pd.Series, bajo: pd.Series, cierre: pd.Series, periodo: int) -> np.ndarray:
    """1 si +DI > -DI, -1 si -DI > +DI, 0 si empatan o no hay calentamiento (ambos DI comparten divisor)."""
    _, mas, menos = _rango_y_movimientos(alto, bajo, cierre)
    return np.sign(np.nan_to_num(wilder(mas, periodo) - wilder(menos, periodo))).astype(int)


def adx(alto: pd.Series, bajo: pd.Series, cierre: pd.Series, periodo: int) -> np.ndarray:
    """ADX de Wilder en [0, 1]."""
    _, mas, menos = _rango_y_movimientos(alto, bajo, cierre)
    suma_mas, suma_menos = wilder(mas, periodo), wilder(menos, periodo)
    suma = suma_mas + suma_menos
    dx = np.divide(100.0 * abs(suma_mas - suma_menos), suma, out=np.zeros(len(suma)), where=suma > 0)
    dx[np.isnan(suma)] = np.nan
    return wilder(dx, periodo) / 100.0


def rsi(cierre: pd.Series, periodo: int) -> np.ndarray:
    """RSI de Wilder en [0, 1]."""
    delta = cierre.diff().to_numpy(float)
    ganancia, perdida = wilder(np.clip(delta, 0, None), periodo), wilder(np.clip(-delta, 0, None), periodo)
    total = ganancia + perdida
    sin_movimiento = 1 / 2  # sin ganancias ni pérdidas, equilibrio
    salida = np.divide(ganancia, total, out=np.full(len(total), sin_movimiento), where=total > 0)
    salida[np.isnan(total)] = np.nan
    return salida


def ema(valores: np.ndarray, periodo: int) -> np.ndarray:
    """Media exponencial con alfa = 2 / (periodo + 1), sembrada con el primer valor."""
    alfa = 2.0 / (periodo + 1)
    salida = np.empty(len(valores))
    salida[0] = valores[0]
    for i in range(1, len(valores)):
        salida[i] = salida[i - 1] + alfa * (valores[i] - salida[i - 1])
    return salida
