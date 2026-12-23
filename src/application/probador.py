"""Probador: simula una función de decisión sobre el histórico con las salidas reales del EA.

La decisión (`decidir(punto) -> Orden | None`) llega de fuera: es la misma función que usa la operativa.
"""
from collections import Counter

import numpy as np
import pandas as pd

from src.application.decision import Configuracion, Mercado, decidir
from src.domain.cuenta import EstadoCuenta
from src.domain.gatillo import direccion_gatillo
from src.domain.indicadores import adx
from src.domain.riesgo import valor_pip_eur
from src.domain.salidas import ParametrosSalida, bloqueos_ea
from src.domain.simulador import Orden, Punto, resumen, simular_puntos
from src.domain.temporalidad import Temporalidad
from src.domain.vela_parcial import con_vela_en_formacion


def a_barras(velas: pd.DataFrame) -> dict:
    """Velas de `leer_velas` (índice = hora del bróker) a arrays: t en segundos, o, h, l, c."""
    return {"t": velas.index.to_numpy().astype("datetime64[s]").astype("int64").astype(float), "o": velas["open"].to_numpy(float),
            "h": velas["high"].to_numpy(float), "l": velas["low"].to_numpy(float), "c": velas["close"].to_numpy(float)}


def probar_puntos(h1, m1, puntos, decidir, *, pip, spread_pips, comision_lote, tolerancia_pips, tramos):
    """{"ops", "resumen", "tramos"} decidiendo en `puntos` con `decidir(punto)`. `m1` puede ser None: entonces,
    peor caso dentro de cada H1."""
    fino = None
    if m1 is not None:
        fino = a_barras(m1[m1.index >= h1.index[0]])
    ops = simular_puntos(puntos, a_barras(h1), fino, decidir, pip=pip, spread_pips=spread_pips,
                         comision_lote=comision_lote, tolerancia_pips=tolerancia_pips)
    n = len(ops)
    partes = [resumen(ops[k * n // tramos:(k + 1) * n // tramos]) for k in range(tramos)]
    return {"ops": ops, "resumen": resumen(ops), "tramos": partes}


def a_orden(direccion, operacion, *, ppl_eur, salida, bloqueo_eur) -> Orden:
    """`Operacion` de riesgo + aseguramientos del EA = `Orden` del simulador."""
    return Orden(direccion, operacion.sl_pips, operacion.tp_pips, operacion.lotes, ppl_eur,
                 bloqueos_ea(salida, sl_pips=operacion.sl_pips, euros_por_pip=operacion.lotes * ppl_eur,
                             bloqueo_eur=bloqueo_eur))


class DecisorHistorico:
    """La decisión del simulador, con la misma función de decisión y las mismas velas que la operativa.

    En cada punto se decide con las últimas `n_velas` velas, la última en formación (hecha con M1), y se entra en
    la apertura del punto (bid; la compra paga además el spread). La hora del bróker es la del punto.
    Un dato que falta no se rellena: no se abre y se cuenta en `sin_dato`."""

    def __init__(self, velas: pd.DataFrame, adx_superior: pd.Series, cambio_eur: pd.Series, conf: Configuracion,
                 salida: ParametrosSalida, *, n_velas: int, temporalidad: Temporalidad, spread_pips: float,
                 equity_eur: float, m1: pd.DataFrame):
        self._velas, self._adx, self._cambio, self._m1 = velas, adx_superior, cambio_eur, m1
        self._conf, self._salida, self._n, self._spread = conf, salida, n_velas, spread_pips
        self._duracion = temporalidad.duracion
        self._estado = EstadoCuenta(equity_eur, equity_eur, equity_eur, 0, 0, 0, 0.0)
        self.sin_dato = Counter()

    def __call__(self, p: Punto):
        i = p.i_h1
        if i + 1 < self._n:
            raise ValueError(f"la vela {i} no tiene una ventana de {self._n} velas")
        t = pd.Timestamp(p.t_decision, unit="s")
        cerradas = self._velas.iloc[i - self._n + 1:i + 1][["high", "low", "close"]]
        velas = con_vela_en_formacion(cerradas, self._m1, t, self._duracion, p.precio_apertura)
        if velas is None:
            self.sin_dato["vela_parcial"] += 1
            return None
        velas = velas.iloc[-self._n:]
        c = self._conf
        direccion = direccion_gatillo(velas, c.periodo_wilder)
        if direccion == 0:
            return None
        cambio = float(self._cambio.iloc[i])
        if np.isnan(cambio):
            self.sin_dato["tipo_eur"] += 1
            return None
        adx_superior = float(self._adx.iloc[i])
        precio = p.precio_apertura + (self._spread * c.par.pip_size if direccion == 1 else 0.0)
        mercado = Mercado(velas, None if np.isnan(adx_superior) else adx_superior, t.hour, self._spread, precio,
                          cambio, self._estado)
        d = decidir(mercado, c)
        if d.operacion is None or not d.operacion.ok:
            return None
        return a_orden(d.direccion, d.operacion, ppl_eur=valor_pip_eur(c.par, cambio), salida=self._salida,
                       bloqueo_eur=c.par.bloqueo_min_eur)


def adx_superior_por_barra(velas: pd.DataFrame, periodo_wilder: int, temporalidad: Temporalidad) -> pd.Series:
    """ADX de la última vela superior ya cerrada al cerrar cada vela (y válido durante toda la siguiente).

    Una vela superior cuenta desde el instante en que cierra, también para la vela que cierra con ella."""
    sup = velas.resample(temporalidad.duracion_superior).agg({"high": "max", "low": "min", "close": "last"}).dropna()
    cerrada = pd.Series(adx(sup["high"], sup["low"], sup["close"], periodo_wilder),
                        index=sup.index + temporalidad.duracion_superior)
    serie = cerrada.reindex(velas.index + temporalidad.duracion, method="ffill")
    serie.index = velas.index
    return serie
