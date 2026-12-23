"""Paridad: con las mismas velas y el mismo instante, el probador decide lo mismo que la operativa."""
import asyncio

import numpy as np
import pandas as pd
import pytest

from falsos import RepoFalso, configuracion
from src.application.ciclo import ParCiclo, ParametrosCiclo, SolicitudCiclo, ciclo
from src.application.probador import DecisorHistorico, adx_superior_por_barra
from src.domain.riesgo import Par
from src.domain.salidas import ParametrosSalida
from src.domain.simulador import Punto
from src.domain.temporalidad import TEMPORALIDADES

N_VELAS = 100
SALIDA = ParametrosSalida(12.0, 0.75, 3.3, 0.25, 15.0)
REGLA = {"H1": "1h", "H4": "4h", "D1": "1D"}
AGREGA = {"open": "first", "high": "max", "low": "min", "close": "last"}


def mundo(regla, velas_n, escala=1.0):
    por_vela = int(pd.Timedelta(regla) / pd.Timedelta("1min"))
    k = np.arange(velas_n)
    cierres = escala * (1.1 + 0.0004 * k + 0.004 * np.sin(k / 3))
    minutos = pd.date_range("2026-01-05 00:00", periods=velas_n * por_vela, freq="1min")
    c = np.interp(np.arange(len(minutos)) / por_vela, k, cierres)
    ancho = 0.00005 * escala
    return pd.DataFrame({"open": c, "high": c + ancho, "low": c - ancho, "close": c}, index=minutos)


class PuenteParidad:
    """Lo que entregaría MT5 en `t`: velas hechas con las M1 anteriores más el precio de `t` (la última, en formación)."""

    def __init__(self, simbolo, m1, t, cambio):
        self.simbolo, self.m1, self.t, self.cambio = simbolo, m1, t, cambio

    async def velas(self, simbolo, marco, cantidad):
        if simbolo != self.simbolo:
            return pd.DataFrame({"close": [self.cambio]}, index=[self.t.floor("1h")])
        precio = float(self.m1.loc[self.t, "open"])
        ahora = pd.DataFrame({"open": [precio], "high": [precio], "low": [precio], "close": [precio]}, index=[self.t])
        hasta_t = pd.concat([self.m1[self.m1.index < self.t], ahora])
        return hasta_t.resample(REGLA[marco]).agg(AGREGA).dropna().iloc[-cantidad:]

    async def cuenta(self):
        return 1000.0, 1000.0

    async def posiciones(self):
        return []


@pytest.mark.parametrize("marco,velas_n,par", [
    ("H1", 160, Par("USDCHF", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)),
    ("H4", 400, Par("USDCHF", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)),
    ("H1", 160, Par("USDJPY", 0.01, 100000, 0.01, 0.5, 0.01, 4.0)),
])
def test_misma_decision_que_el_ciclo(marco, velas_n, par):
    jpy = par.pip_size == 0.01
    escala, cambio = (136.0, 160.0) if jpy else (1.0, 0.95)  # cambio: divisa de cotización por EUR, constante
    tf = TEMPORALIDADES[marco]
    m1 = mundo(REGLA[marco], velas_n, escala)
    velas = m1.resample(REGLA[marco]).agg(AGREGA)
    conf = configuracion(par)
    decisor = DecisorHistorico(velas, adx_superior_por_barra(velas, 14, tf), pd.Series(cambio, index=velas.index),
                               conf, SALIDA, n_velas=N_VELAS, temporalidad=tf, spread_pips=0.5, equity_eur=1000.0,
                               m1=m1)
    pares = {par.simbolo: ParCiclo(conf, "EURXXX", True)}
    params = ParametrosCiclo(tf, N_VELAS, 200)
    paso = max(1, (len(velas) - N_VELAS) // 40)
    ordenes = 0
    for i in range(N_VELAS - 1, len(velas) - 1, paso):
        for minuto in (0, 25, 50):
            t = velas.index[i + 1] + pd.Timedelta(minutes=minuto)
            precio = float(m1.loc[t, "open"])
            esperado = decisor(Punto(float(t.timestamp()), float(t.timestamp()), precio, i))
            s = SolicitudCiclo(par.simbolo, 0, precio, precio + 0.5 * par.pip_size, float(t.timestamp()))
            r = asyncio.run(ciclo(RepoFalso(), PuenteParidad(par.simbolo, m1, t, cambio), pares, params, "c", s))
            if esperado is None:
                assert r.decision == "HOLD", (t, r)
                continue
            ordenes += 1
            assert (r.decision, r.volumen) == ({1: "BUY", -1: "SELL"}[esperado.direccion], esperado.lotes), t
            assert (r.sl_pips, r.tp_pips) == pytest.approx((esperado.sl_pips, esperado.tp_pips)), t
    assert ordenes > 0, "el escenario debe producir órdenes para que la paridad signifique algo"
