"""Vela en formación (H1, H4…) reconstruida con M1, y los puntos de decisión dentro de cada vela.

Lo que falta no se inventa: una vela sin M1 completas hasta el instante de decidir no tiene vela parcial."""
from typing import Optional

import numpy as np
import pandas as pd

from src.domain.simulador import Punto, paso_de

COLUMNAS = ("high", "low", "close")


def con_vela_en_formacion(cerradas: pd.DataFrame, m1: pd.DataFrame, t: pd.Timestamp, duracion: pd.Timedelta,
                          precio_t: float) -> Optional[pd.DataFrame]:
    """`cerradas`: velas de `duracion` ya cerradas en `t` (quien llama decide cuántas); `m1`: velas de un minuto.

    Devuelve high, low y close de `cerradas` más la vela en curso en `t`, como la entrega MT5: las M1 anteriores a
    `t` más `precio_t`, el precio conocido en `t` (cierra en él). En su inicio es una vela recién abierta en
    `precio_t`. None si `t` no es el inicio y no hay ninguna M1 entre el inicio de la vela y `t`."""
    inicio = t.floor(duracion)
    if len(cerradas) and cerradas.index[-1] + duracion > inicio:
        raise ValueError(f"la vela {cerradas.index[-1]} no está cerrada en {t}")
    alto = bajo = precio_t
    if t > inicio:
        desde, hasta = m1.index.searchsorted(inicio), m1.index.searchsorted(t)
        if desde == hasta:
            return None
        alto = max(float(m1["high"].to_numpy()[desde:hasta].max()), precio_t)
        bajo = min(float(m1["low"].to_numpy()[desde:hasta].min()), precio_t)
    valores = np.vstack([_columnas(cerradas), [[alto, bajo, precio_t]]])
    indice = pd.DatetimeIndex(np.append(cerradas.index.to_numpy(), inicio.to_datetime64()))
    return pd.DataFrame(valores, index=indice, columns=list(COLUMNAS))


def _columnas(velas: pd.DataFrame) -> np.ndarray:
    """high, low y close como matriz; sin copiar columnas si ya vienen solas y en ese orden."""
    if list(velas.columns) == list(COLUMNAS):
        return velas.to_numpy(float)
    return np.column_stack([velas[k].to_numpy(float) for k in COLUMNAS])


def precio_en(m1: pd.DataFrame, t: pd.Timestamp) -> Optional[float]:
    """Último precio conocido en `t`, como el cierre de la vela en curso que entrega MT5: la apertura de la M1 de
    `t` si existe; si no, el cierre de la última M1 anterior. None si no hay ninguna (o el precio falta)."""
    k = int(m1.index.searchsorted(t))
    if k < len(m1) and m1.index[k] == t:
        precio = float(m1["open"].iloc[k])
    elif k > 0:
        precio = float(m1["close"].iloc[k - 1])
    else:
        return None
    return None if np.isnan(precio) else precio


def _m1_completa(m1: dict, t: float, k_inicio: int, minutos: int) -> Optional[int]:
    """El índice de la M1 que abre en `t` si están todas las M1 desde el inicio de la vela; None si falta alguna."""
    k = int(np.searchsorted(m1["t"], t))
    completa = k < len(m1["t"]) and m1["t"][k] == t and k - k_inicio == minutos
    return k if completa else None


def puntos_intra(h1: dict, m1: dict, cada_min: int, calentamiento: int) -> tuple[list[Punto], int]:
    """Un punto cada `cada_min` minutos dentro de cada vela posterior al calentamiento.

    El de :00 es el de siempre: se decide al cierre de la vela anterior y se entra en la apertura H1.
    Los demás se deciden y entran en la apertura de su M1, y solo existen si hay una M1 por cada minuto
    transcurrido de la hora; si no, se saltan y se cuentan. Devuelve (puntos, saltados)."""
    paso_h1, paso_m1 = paso_de(h1), paso_de(m1)
    por_hora = int(paso_h1 // (cada_min * paso_m1))
    if por_hora * cada_min * paso_m1 != paso_h1:
        raise ValueError(f"cada_min={cada_min} no divide la vela")
    puntos, saltados = [], 0
    for i in range(calentamiento, len(h1["t"]) - 1):
        inicio = float(h1["t"][i + 1])
        puntos.append(Punto(float(h1["t"][i] + paso_h1), inicio, float(h1["o"][i + 1]), i))
        k_inicio = int(np.searchsorted(m1["t"], inicio))
        for n in range(1, por_hora):
            t = inicio + n * cada_min * paso_m1
            k = _m1_completa(m1, t, k_inicio, n * cada_min)
            if k is None:
                saltados += 1
            else:
                puntos.append(Punto(t, t, float(m1["o"][k]), i))
    return puntos, saltados
