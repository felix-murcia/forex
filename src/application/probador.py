"""Probador: simula una función de decisión sobre el histórico con las salidas reales del EA.

La decisión (`decidir(i, apertura) -> Orden | None`) llega de fuera: es la misma función que usará la operativa.
"""
import pandas as pd

from src.domain.indicadores import adx
from src.domain.salidas import bloqueos_ea
from src.domain.simulador import Orden, resumen, simular


def a_barras(velas: pd.DataFrame) -> dict:
    """Velas de `leer_velas` (índice = hora del bróker) a arrays: t en segundos, o, h, l, c."""
    return {"t": velas.index.to_numpy().astype("datetime64[s]").astype("int64").astype(float), "o": velas["open"].to_numpy(float),
            "h": velas["high"].to_numpy(float), "l": velas["low"].to_numpy(float), "c": velas["close"].to_numpy(float)}


def probar(h1, m1, decidir, *, pip, spread_pips, comision_lote, calentamiento, tolerancia_pips, tramos):
    """{"ops", "resumen", "tramos"}. `m1` puede ser None: entonces, peor caso dentro de cada H1."""
    fino = None
    if m1 is not None:
        fino = a_barras(m1[m1.index >= h1.index[0]])
    ops = simular(a_barras(h1), fino, decidir, pip=pip, spread_pips=spread_pips, comision_lote=comision_lote,
                  calentamiento=calentamiento, tolerancia_pips=tolerancia_pips)
    n = len(ops)
    partes = [resumen(ops[k * n // tramos:(k + 1) * n // tramos]) for k in range(tramos)]
    return {"ops": ops, "resumen": resumen(ops), "tramos": partes}


def a_orden(direccion, operacion, *, ppl_eur, salida, bloqueo_eur) -> Orden:
    """`Operacion` de riesgo + aseguramientos del EA = `Orden` del simulador."""
    return Orden(direccion, operacion.sl_pips, operacion.tp_pips, operacion.lotes, ppl_eur,
                 bloqueos_ea(salida, sl_pips=operacion.sl_pips, euros_por_pip=operacion.lotes * ppl_eur,
                             bloqueo_eur=bloqueo_eur))


def adx_h4_por_barra(h1: pd.DataFrame, periodo_wilder: int) -> pd.Series:
    """ADX de la última H4 ya cerrada, para cada vela H1 (la H4 en formación no cuenta)."""
    h4 = h1.resample("4h").agg({"high": "max", "low": "min", "close": "last"}).dropna()
    serie = pd.Series(adx(h4["high"], h4["low"], h4["close"], periodo_wilder), index=h4.index)
    return serie.shift(1).reindex(h1.index, method="ffill")
