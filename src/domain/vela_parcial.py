"""Vela H1 en formación reconstruida con M1, y los puntos de decisión dentro de cada hora.

Lo que falta no se inventa: una hora sin M1 completas hasta el instante de decidir no tiene vela parcial."""
from typing import Optional

import numpy as np
import pandas as pd

from src.domain.simulador import Punto, paso_de

DURACION_H1 = pd.Timedelta(hours=1)


def con_vela_en_formacion(cerradas: pd.DataFrame, m1: pd.DataFrame, t: pd.Timestamp) -> Optional[pd.DataFrame]:
    """`cerradas`: velas H1 ya cerradas en `t` (quien llama decide cuántas); `m1`: velas de un minuto.

    Devuelve high, low y close de `cerradas` más la vela de la hora de `t` hecha con las M1 anteriores a `t`.
    En el minuto :00 no hay vela parcial. None si no hay ninguna M1 entre el inicio de la hora y `t`."""
    inicio = t.floor("h")
    columnas = cerradas[["high", "low", "close"]]
    if len(cerradas) and cerradas.index[-1] + DURACION_H1 > inicio:
        raise ValueError(f"la vela {cerradas.index[-1]} no está cerrada en {t}")
    if t == inicio:
        return columnas
    desde, hasta = m1.index.searchsorted(inicio), m1.index.searchsorted(t)
    if desde == hasta:
        return None
    tramo = m1.iloc[desde:hasta]
    parcial = pd.DataFrame({"high": [tramo["high"].max()], "low": [tramo["low"].min()],
                            "close": [tramo["close"].iloc[-1]]}, index=[inicio])
    return pd.concat([columnas, parcial])


def puntos_intra(h1: dict, m1: dict, cada_min: int, calentamiento: int) -> tuple[list[Punto], int]:
    """Un punto cada `cada_min` minutos dentro de la hora de cada vela H1 posterior al calentamiento.

    El de :00 es el de siempre: se decide al cierre de la vela anterior y se entra en la apertura H1.
    Los demás se deciden y entran en la apertura de su M1, y solo existen si hay una M1 por cada minuto
    transcurrido de la hora; si no, se saltan y se cuentan. Devuelve (puntos, saltados)."""
    paso_h1, paso_m1 = paso_de(h1), paso_de(m1)
    por_hora = int(paso_h1 // (cada_min * paso_m1))
    if por_hora * cada_min * paso_m1 != paso_h1:
        raise ValueError(f"cada_min={cada_min} no divide la hora")
    puntos, saltados = [], 0
    for i in range(calentamiento, len(h1["t"]) - 1):
        inicio = float(h1["t"][i + 1])
        puntos.append(Punto(float(h1["t"][i] + paso_h1), inicio, float(h1["o"][i + 1]), i))
        k_inicio = int(np.searchsorted(m1["t"], inicio))
        for n in range(1, por_hora):
            t = inicio + n * cada_min * paso_m1
            k = int(np.searchsorted(m1["t"], t))
            completa = k < len(m1["t"]) and m1["t"][k] == t and k - k_inicio == n * cada_min
            if completa:
                puntos.append(Punto(t, t, float(m1["o"][k]), i))
            else:
                saltados += 1
    return puntos, saltados
