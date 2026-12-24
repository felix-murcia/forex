"""Decisión común: sentido (DI dominante) + filtros + cuenta + riesgo. La usan por igual el probador y la operativa.
No hay gatillo: cada consulta decide y solo los filtros dicen si se abre."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.domain.cuenta import EstadoCuenta, ParametrosCuenta, motivos_cuenta
from src.domain.filtros import Contexto, Filtro, motivos_bloqueo
from src.domain.indicadores import atr, direccion_di
from src.domain.lectura import ParametrosLectura, leer
from src.domain.riesgo import Operacion, ParametrosRiesgo, Par, preparar, preparar_atr
from src.domain.ruptura import ParametrosRuptura


@dataclass(frozen=True)
class Configuracion:
    par: Par
    riesgo: ParametrosRiesgo
    filtros: tuple[Filtro, ...]   # en el orden en que se dan los motivos
    cuenta: ParametrosCuenta
    lectura: ParametrosLectura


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
                            velas["close"].to_numpy(float), c.lectura.periodo_wilder)[-1])


def decidir(m: Mercado, c: Configuracion) -> Decision:
    direccion = sentido(m.velas, c)
    if direccion == 0:
        return Decision(0, None, ["sin dirección"])
    lectura = leer(m.velas, c.lectura)   # con la vela en formación, como el sentido
    motivos = motivos_bloqueo(c.filtros, Contexto(lectura, direccion, m.hora_broker, m.precio))
    motivos += motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos)
    alto, bajo = (m.velas[k].to_numpy(float) for k in ("high", "low"))
    op = preparar(c.par, c.riesgo, direccion, float(m.precio), m.estado.equity, lectura.atr, alto, bajo,
                  m.divisa_por_eur, m.spread_pips)
    return Decision(direccion, op, [] if op.ok else [op.motivo])


def decidir_ruptura(m: Mercado, direccion: int, c: Configuracion, r: ParametrosRuptura) -> Decision:
    """Entrada en contra de la ruptura H4 (`m.velas` son las H4 cerradas): solo la cuenta y el riesgo, con SL y TP
    fijos en ATR de H4. Ni lateral, ni agotamiento, ni separación de los DI."""
    motivos = motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos)
    rango = float(atr(m.velas["high"], m.velas["low"], m.velas["close"], c.lectura.periodo_wilder)[-1])
    if rango != rango:
        return Decision(direccion, None, ["sin dato: ATR H4"])
    op = preparar_atr(c.par, c.riesgo, direccion, float(m.precio), m.estado.equity, rango, r.sl_atr, r.tp_atr,
                      m.divisa_por_eur, m.spread_pips)
    return Decision(direccion, op, [] if op.ok else [op.motivo])
