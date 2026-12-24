"""Decisión común: sentido (DI dominante) + filtros + cuenta + riesgo. La usan por igual el probador y la operativa.
No hay gatillo: cada consulta decide y solo los filtros dicen si se abre."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.domain.cuenta import EstadoCuenta, ParametrosCuenta, motivos_cuenta
from src.domain.filtros import ParametrosFiltros, extension_en_precio, motivos_bloqueo
from src.domain.indicadores import atr, di, direccion_di, ema
from src.domain.lateral import ParametrosLateral, es_lateral
from src.domain.riesgo import Operacion, ParametrosRiesgo, Par, preparar, preparar_atr
from src.domain.ruptura import ParametrosRuptura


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
    velas: pd.DataFrame         # high, low, close de la temporalidad de operar; la última puede estar en formación
    hora_broker: int
    spread_pips: Optional[float]
    precio: float               # precio de entrada (ask si compra, bid si vende)
    divisa_por_eur: float
    estado: EstadoCuenta


@dataclass(frozen=True)
class Decision:
    direccion: int
    operacion: Optional[Operacion]
    motivos: list


def sentido(velas: pd.DataFrame, c: Configuracion) -> int:
    """1 compra si +DI > −DI en la última vela (la de formación), -1 venta si −DI > +DI, 0 si empatan o falta
    calentamiento."""
    return int(direccion_di(velas["high"].to_numpy(float), velas["low"].to_numpy(float),
                            velas["close"].to_numpy(float), c.periodo_wilder)[-1])


def decidir(m: Mercado, c: Configuracion) -> Decision:
    direccion = sentido(m.velas, c)
    if direccion == 0:
        return Decision(0, None, ["sin dirección"])
    alto, bajo, cierre = (m.velas[k].to_numpy(float) for k in ("high", "low", "close"))
    rango = float(atr(alto, bajo, cierre, c.periodo_wilder)[-1])
    media = float(ema(cierre, c.ema_periodo)[-1])
    ultimo = float(cierre[-1])
    extension = (ultimo - media) / rango if rango > 0 else None
    if extension is not None:
        extension = extension_en_precio(extension, direccion, ultimo, m.precio, rango)
    mas, menos = di(alto, bajo, cierre, c.periodo_wilder)
    separacion = direccion * float(mas[-1] - menos[-1])   # con la vela en formación, como los demás filtros
    motivos = motivos_bloqueo(direccion, m.hora_broker, extension, separacion,
                              es_lateral(m.velas, c.lateral), c.filtros)
    motivos += motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos)
    op = preparar(c.par, c.riesgo, direccion, float(m.precio), m.estado.equity, rango, alto, bajo, m.divisa_por_eur,
                 m.spread_pips)
    return Decision(direccion, op, [] if op.ok else [op.motivo])


def decidir_ruptura(m: Mercado, direccion: int, c: Configuracion, r: ParametrosRuptura) -> Decision:
    """Entrada en contra de la ruptura H4 (`m.velas` son las H4 cerradas): solo la cuenta y el riesgo, con SL y TP
    fijos en ATR de H4. Ni lateral, ni agotamiento, ni separación de los DI."""
    motivos = motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos)
    rango = float(atr(m.velas["high"], m.velas["low"], m.velas["close"], c.periodo_wilder)[-1])
    if rango != rango:
        return Decision(direccion, None, ["sin dato: ATR H4"])
    op = preparar_atr(c.par, c.riesgo, direccion, float(m.precio), m.estado.equity, rango, r.sl_atr, r.tp_atr,
                      m.divisa_por_eur, m.spread_pips)
    return Decision(direccion, op, [] if op.ok else [op.motivo])
