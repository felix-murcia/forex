"""Decisión común: gatillo + filtros + cuenta + riesgo. La usan por igual el probador y la operativa."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.domain.cuenta import EstadoCuenta, ParametrosCuenta, motivos_cuenta
from src.domain.filtros import ParametrosFiltros, extension_en_precio, motivos_bloqueo
from src.domain.gatillo import direccion_gatillo
from src.domain.indicadores import atr, di, ema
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
    gatillo_ventana_velas: int


@dataclass(frozen=True)
class Mercado:
    velas: pd.DataFrame         # high, low, close de la temporalidad de operar; la última puede estar en formación
    cerradas: int               # cuántas de `velas`, desde el principio, están cerradas: el gatillo solo mira esas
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


def senal(velas: pd.DataFrame, cerradas: int, c: Configuracion) -> int:
    """Gatillo con las velas cerradas: un cruce que solo existe en la vela en formación aún no cuenta."""
    return direccion_gatillo(velas.iloc[:cerradas], c.periodo_wilder, c.gatillo_ventana_velas)


def decidir(m: Mercado, c: Configuracion) -> Decision:
    direccion = senal(m.velas, m.cerradas, c)
    if direccion == 0:
        return Decision(0, None, ["sin señal"])
    alto, bajo, cierre = (m.velas[k].to_numpy(float) for k in ("high", "low", "close"))
    rango = float(atr(alto, bajo, cierre, c.periodo_wilder)[-1])
    media = float(ema(cierre, c.ema_periodo)[-1])
    ultimo = float(cierre[-1])
    extension = (ultimo - media) / rango if rango > 0 else None
    if extension is not None:
        extension = extension_en_precio(extension, direccion, ultimo, m.precio, rango)
    mas, menos = di(alto, bajo, cierre, c.periodo_wilder)
    separacion = direccion * float(mas[-1] - menos[-1])   # con la vela en formación, como los demás filtros
    motivos = motivos_bloqueo(direccion, m.hora_broker, m.spread_pips, extension, separacion,
                              es_lateral(m.velas, c.lateral), c.filtros)
    motivos += motivos_cuenta(m.estado, c.cuenta)
    if motivos:
        return Decision(direccion, None, motivos)
    op = preparar(c.par, c.riesgo, direccion, float(m.precio), m.estado.equity, rango, alto, bajo, m.divisa_por_eur)
    return Decision(direccion, op, [] if op.ok else [op.motivo])
