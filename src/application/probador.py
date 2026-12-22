"""Probador: simula una función de decisión sobre el histórico con las salidas reales del EA.

La decisión (`decidir(i, apertura) -> Orden | None`) llega de fuera: es la misma función que usará la operativa.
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
from src.domain.simulador import Orden, Punto, puntos_h1, resumen, simular_puntos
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


def probar(h1, m1, decidir, *, pip, spread_pips, comision_lote, calentamiento, tolerancia_pips, tramos):
    """Como `probar_puntos`, decidiendo al cierre de cada H1 con `decidir(i, apertura)`."""
    return probar_puntos(h1, m1, puntos_h1(a_barras(h1), calentamiento), lambda p: decidir(p.i_h1, p.precio_apertura),
                         pip=pip, spread_pips=spread_pips, comision_lote=comision_lote,
                         tolerancia_pips=tolerancia_pips, tramos=tramos)


def a_orden(direccion, operacion, *, ppl_eur, salida, bloqueo_eur) -> Orden:
    """`Operacion` de riesgo + aseguramientos del EA = `Orden` del simulador."""
    return Orden(direccion, operacion.sl_pips, operacion.tp_pips, operacion.lotes, ppl_eur,
                 bloqueos_ea(salida, sl_pips=operacion.sl_pips, euros_por_pip=operacion.lotes * ppl_eur,
                             bloqueo_eur=bloqueo_eur))


class DecisorHistorico:
    """La decisión del simulador, con la misma función de decisión y la misma ventana de velas que la operativa.

    Variante A: se decide al cerrar la vela `i` con las H1 cerradas (`__call__(i, apertura)`) y se entra en la
    apertura de la `i + 1` (bid); la compra paga además el spread.
    Variantes B y C: se decide en cualquier punto de la hora (`en_punto`) con la vela en formación hecha con M1.
    En B esa vela también da el gatillo y el lateral; en C solo ATR, EMA y RSI, y el resto sale de las cerradas.
    Un dato que falta no se rellena: no se abre y se cuenta en `sin_dato`."""

    def __init__(self, h1: pd.DataFrame, adx_h4: pd.Series, cambio_eur: pd.Series, conf: Configuracion,
                 salida: ParametrosSalida, *, velas_h1: int, spread_pips: float, equity_eur: float,
                 variante: str = "A", m1: pd.DataFrame = None):
        if variante not in ("A", "B", "C"):
            raise ValueError(f"variante desconocida: {variante}")
        if variante != "A" and m1 is None:
            raise ValueError(f"la variante {variante} necesita velas M1")
        self._h1, self._adx, self._cambio, self._m1, self._variante = h1, adx_h4, cambio_eur, m1, variante
        self._conf, self._salida, self._velas, self._spread = conf, salida, velas_h1, spread_pips
        self._estado = EstadoCuenta(equity_eur, equity_eur, equity_eur, 0, 0, 0, 0.0)
        self.sin_dato = Counter()

    def _ventana(self, i: int) -> pd.DataFrame:
        if i + 1 < self._velas:
            raise ValueError(f"la vela {i} no tiene una ventana de {self._velas} velas")
        return self._h1.iloc[i - self._velas + 1:i + 1][["high", "low", "close"]]

    def __call__(self, i: int, apertura: float):
        ventana = self._ventana(i)
        return self._decidir(i, apertura, ventana, ventana)

    def en_punto(self, p: Punto):
        if self._variante == "A":
            return self(p.i_h1, p.precio_apertura)
        ventana = self._ventana(p.i_h1)
        actual = con_vela_en_formacion(ventana, self._m1, pd.Timestamp(p.t_decision, unit="s"))
        if actual is None:
            self.sin_dato["vela_parcial"] += 1
            return None
        return self._decidir(p.i_h1, p.precio_apertura, actual if self._variante == "B" else ventana, actual)

    def _decidir(self, i: int, apertura: float, h1: pd.DataFrame, actual: pd.DataFrame):
        c = self._conf
        direccion = direccion_gatillo(h1, c.periodo_wilder)
        if direccion == 0:
            return None
        cambio = float(self._cambio.iloc[i])
        if np.isnan(cambio):
            self.sin_dato["tipo_eur"] += 1
            return None
        adx_h4 = float(self._adx.iloc[i])
        precio = apertura + (self._spread * c.par.pip_size if direccion == 1 else 0.0)
        mercado = Mercado(h1, None if np.isnan(adx_h4) else adx_h4, int(self._h1.index[i + 1].hour),
                          self._spread, precio, cambio, self._estado, h1_actual=actual)
        d = decidir(mercado, c)
        if d.operacion is None or not d.operacion.ok:
            return None
        return a_orden(d.direccion, d.operacion, ppl_eur=valor_pip_eur(c.par, cambio), salida=self._salida,
                       bloqueo_eur=c.par.bloqueo_min_eur)


def adx_h4_por_barra(h1: pd.DataFrame, periodo_wilder: int) -> pd.Series:
    """ADX de la última H4 ya cerrada cuando cierra cada vela H1, que es cuando la operativa decide.

    Una H4 cuenta desde el instante en que cierra, también para la vela que cierra con ella (la H4 en formación no)."""
    h4 = h1.resample("4h").agg({"high": "max", "low": "min", "close": "last"}).dropna()
    h4_cerrada = pd.Series(adx(h4["high"], h4["low"], h4["close"], periodo_wilder), index=h4.index + pd.Timedelta("4h"))
    serie = h4_cerrada.reindex(h1.index + pd.Timedelta(hours=1), method="ffill")
    serie.index = h1.index
    return serie
