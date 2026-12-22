"""Decisión común: gatillo + filtros + cuenta + riesgo. La usan por igual el probador y la operativa."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.domain.cuenta import EstadoCuenta, ParametrosCuenta, motivos_cuenta
from src.domain.filtros import ParametrosFiltros, extension_en_precio, motivos_bloqueo
from src.domain.gatillo import direccion_gatillo
from src.domain.indicadores import atr, ema, rsi
from src.domain.lateral import ParametrosLateral, es_lateral
from src.domain.riesgo import Operacion, ParametrosRiesgo, Par, preparar


@dataclass(frozen=True)
class Configuracion:
    par: Par
    riesgo: ParametrosRiesgo
    filtros: ParametrosFiltros
    cuenta: ParametrosCuenta
    lateral: ParametrosLateral
    periodo_wilder: int
    ema_periodo: int


@dataclass(frozen=True)
class Mercado:
    h1: pd.DataFrame            # velas H1 cerradas (high, low, close): dan el gatillo, el lateral y los niveles
    adx_h4: Optional[float]
    hora_broker: int
    spread_pips: Optional[float]
    precio: float               # precio de entrada (ask si compra, bid si vende)
    divisa_por_eur: float
    estado: EstadoCuenta
    h1_actual: pd.DataFrame     # las mismas velas y, si se decide dentro de la hora, la vela en formación: dan ATR, EMA y RSI


@dataclass(frozen=True)
class Decision:
    direccion: int
    operacion: Optional[Operacion]
    motivos: list


def decidir(m: Mercado, c: Configuracion) -> Decision:
    direccion = direccion_gatillo(m.h1, c.periodo_wilder)
    if direccion == 0:
        return Decision(0, None, ["sin señal"])
    alto, bajo = m.h1["high"], m.h1["low"]
    actual = m.h1_actual
    cierre = actual["close"]
    rango = float(atr(actual["high"], actual["low"], cierre, c.periodo_wilder)[-1])
    media = float(ema(cierre.to_numpy(), c.ema_periodo)[-1])
    ultimo = float(cierre.iloc[-1])
    extension = (ultimo - media) / rango if rango > 0 else None
    if extension is not None:
        extension = extension_en_precio(extension, direccion, ultimo, m.precio, rango)
    serie_rsi = rsi(cierre, c.periodo_wilder)
    motivos = motivos_bloqueo(direccion, m.hora_broker, m.spread_pips, extension,
                              float(serie_rsi[-1]), float(serie_rsi[-2]), es_lateral(m.h1, m.adx_h4, c.lateral),
                              c.filtros)
    motivos += motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos)
    op = preparar(c.par, c.riesgo, direccion, float(m.precio), m.estado.equity, rango, alto, bajo, m.divisa_por_eur)
    return Decision(direccion, op, [] if op.ok else [op.motivo])
