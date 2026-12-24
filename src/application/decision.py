"""Decisión común: sentido (DI dominante) + filtros + cuenta + riesgo. La usan por igual el probador y la operativa.
No hay gatillo: cada consulta decide y solo los filtros dicen si se abre."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.domain.bloqueo_perdida import BloqueoPerdida
from src.domain.cuenta import EstadoCuenta, ParametrosCuenta, motivos_cuenta
from src.domain.filtros import Contexto, Filtro, motivos_bloqueo
from src.domain.lectura import Lectura, ParametrosLectura
from src.domain.niveles import Niveles
from src.domain.riesgo import (Cuenta, Distancias, Entrada, Operacion, ParametrosRiesgo, Par, preparar,
                                preparar_atr)
from src.domain.ruptura import ParametrosRuptura
from src.domain.sentido import sentido


@dataclass(frozen=True)
class Configuracion:
    par: Par
    riesgo: ParametrosRiesgo
    filtros: tuple[Filtro, ...]   # en el orden en que se dan los motivos
    cuenta: ParametrosCuenta
    lectura: ParametrosLectura
    bloqueo_perdida: Optional[BloqueoPerdida]   # None: apagado (BLOQUEO_TRAS_PERDIDA=false)


@dataclass(frozen=True)
class Mercado:
    velas: pd.DataFrame         # high, low, close de la temporalidad de operar; la última puede estar en formación
    lectura: Lectura            # los indicadores de `velas`, calculados una vez por quien arma el mercado
    ahora: pd.Timestamp         # hora del bróker de la decisión
    spread_pips: Optional[float]
    precio: float               # precio de entrada (ask si compra, bid si vende)
    divisa_por_eur: float
    estado: EstadoCuenta
    ultima_perdida: Optional[pd.Timestamp]   # cierre (bróker) de la última pérdida del par; None si no se mira


@dataclass(frozen=True)
class Decision:
    direccion: int
    operacion: Optional[Operacion]
    motivos: list
    atr: Optional[float]        # el de la lectura con la que se decidió, en precio


def _motivos_perdida(m: Mercado, c: Configuracion) -> list[str]:
    motivo = None if c.bloqueo_perdida is None else c.bloqueo_perdida.motivo(m.ahora, m.ultima_perdida)
    return [] if motivo is None else [motivo]


def decidir(m: Mercado, c: Configuracion) -> Decision:
    """Solo orquesta: sentido, filtros, cuenta y riesgo sobre la lectura del mercado. No calcula indicadores."""
    l = m.lectura
    direccion = sentido(l)
    if direccion == 0:
        return Decision(0, None, ["sin dirección"], l.atr)
    motivos = motivos_bloqueo(c.filtros, Contexto(l, direccion, m.ahora.hour, m.precio))
    motivos += _motivos_perdida(m, c) + motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos, l.atr)
    alto, bajo = (m.velas[k].to_numpy(float) for k in ("high", "low"))
    op = preparar(c.par, c.riesgo, Entrada(direccion, float(m.precio), m.spread_pips),
                  Cuenta(m.estado.equity, m.divisa_por_eur), Niveles(l.atr, alto, bajo))
    return Decision(direccion, op, [] if op.ok else [op.motivo], l.atr)


def decidir_ruptura(m: Mercado, direccion: int, c: Configuracion, r: ParametrosRuptura) -> Decision:
    """Entrada en contra de la ruptura H4 (`m.velas` y `m.lectura` son de las H4 cerradas): solo la cuenta y el
    riesgo, con SL y TP fijos en ATR de H4. Ni lateral, ni agotamiento, ni separación de los DI."""
    rango = m.lectura.atr
    motivos = _motivos_perdida(m, c) + motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos, rango)
    if rango is None:
        return Decision(direccion, None, ["sin dato: ATR H4"], rango)
    distancias = Distancias(r.sl_atr * rango / c.par.pip_size, r.tp_atr * rango / c.par.pip_size)
    op = preparar_atr(c.par, c.riesgo, Entrada(direccion, float(m.precio), m.spread_pips),
                      Cuenta(m.estado.equity, m.divisa_por_eur), distancias)
    return Decision(direccion, op, [] if op.ok else [op.motivo], rango)
