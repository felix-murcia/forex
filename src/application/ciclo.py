"""Ciclo de decisión que dispara el EA (/predict): mercado + cuenta -> gatillo, filtros y riesgo -> orden o HOLD.

Se opera en la temporalidad de `.env` (H1 o H4) y se decide en cada consulta del EA con la vela en formación,
como el probador; el ADX del filtro lateral sale de la temporalidad superior, con velas cerradas. Nunca se pide cerrar: solo SL/TP cierran una posición.
"""
from dataclasses import dataclass, field
from typing import Mapping, Optional

import numpy as np
import pandas as pd

from src.application.decision import Configuracion, Mercado, decidir
from src.application.puertos import Posicion, PuenteMercado, Repositorio
from src.domain.cuenta import EstadoCuenta
from src.domain.gatillo import direccion_gatillo
from src.domain.indicadores import adx
from src.domain.riesgo import valor_pip_eur
from src.domain.temporalidad import Temporalidad

TIPOS = {1: "BUY", -1: "SELL"}


@dataclass(frozen=True)
class ParCiclo:
    configuracion: Configuracion
    simbolo_eur: str            # símbolo cuyo cierre da las unidades de la divisa de cotización por 1 EUR
    habilitado: bool


@dataclass(frozen=True)
class ParametrosCiclo:
    temporalidad: Temporalidad
    velas: int                  # velas de la temporalidad de operar que se piden (la última puede estar en formación)
    velas_superior: int         # velas de la temporalidad superior que se piden (para su ADX)


@dataclass(frozen=True)
class SolicitudCiclo:
    simbolo: str
    posicion: int               # lo que el EA ve abierto con su magic: 0 ninguna
    bid: float
    ask: float
    hora_ts: float              # reloj del bróker, en segundos


@dataclass(frozen=True)
class RespuestaCiclo:
    decision: str               # BUY, SELL o HOLD
    ciclo: str
    volumen: float = 0.0
    sl_pips: float = 0.0
    tp_pips: float = 0.0
    sl_precio: float = 0.0
    motivos: list = field(default_factory=list)


def _cerradas(velas: pd.DataFrame, duracion: pd.Timedelta, ahora: pd.Timestamp) -> pd.DataFrame:
    return velas[velas.index + duracion <= ahora]


def _adx(velas: pd.DataFrame, periodo: int) -> Optional[float]:
    valor = float(adx(velas["high"], velas["low"], velas["close"], periodo)[-1])
    return None if np.isnan(valor) else valor


async def _estado_diario(repo: Repositorio, equity: float, dia) -> tuple[float, float]:
    previo = await repo.leer_estado_cuenta()
    inicio = float(previo[1]) if previo and previo[0] == dia else equity
    maxima = max(float(previo[2]), equity) if previo else equity
    await repo.guardar_estado_cuenta(dia, inicio, maxima)
    return inicio, maxima


async def _riesgo_posicion_eur(puente: PuenteMercado, pares: Mapping[str, ParCiclo], p: Posicion,
                               equity: float, riesgo_pct: float) -> float:
    """Pérdida si salta su stop. Sin stop o de un par no configurado: el máximo que arriesga una operación."""
    par = pares.get(p.simbolo)
    if par is None or p.sl <= 0:
        return equity * riesgo_pct
    cambio = float((await puente.velas(par.simbolo_eur, "H1", 1))["close"].iloc[-1])
    pip = par.configuracion.par
    return p.volumen * abs(p.precio - p.sl) / pip.pip_size * valor_pip_eur(pip, cambio)


async def estado_cuenta(puente: PuenteMercado, pares: Mapping[str, ParCiclo], simbolo: str, direccion: int,
                        equity: float, inicio_dia: float, maxima: float) -> EstadoCuenta:
    """Cuenta con las posiciones que MT5 tiene abiertas (todas, también las de otro magic) y su riesgo en euros."""
    abiertas = await puente.posiciones()
    riesgo_pct = pares[simbolo].configuracion.par.riesgo_pct
    riesgo = sum([await _riesgo_posicion_eur(puente, pares, p, equity, riesgo_pct) for p in abiertas])
    return EstadoCuenta(equity, inicio_dia, maxima, sum(p.simbolo == simbolo for p in abiertas), len(abiertas),
                        sum(p.direccion == direccion for p in abiertas), riesgo)


async def _responder(repo: Repositorio, id_ciclo: str, s: SolicitudCiclo, spread_pips: Optional[float],
                     respuesta: RespuestaCiclo) -> RespuestaCiclo:
    await repo.auditar(id_ciclo, "ai_predict_cycle", {"symbol": s.simbolo, "decision": respuesta.decision,
                                                      "reasons": respuesta.motivos, "spread_pips": spread_pips})
    return respuesta


async def ciclo(repo: Repositorio, puente: PuenteMercado, pares: Mapping[str, ParCiclo], p: ParametrosCiclo,
                id_ciclo: str, s: SolicitudCiclo) -> RespuestaCiclo:
    par = pares.get(s.simbolo)
    if par is None:
        return await _responder(repo, id_ciclo, s, None, RespuestaCiclo("HOLD", id_ciclo, motivos=["par no configurado"]))
    c = par.configuracion
    spread = (s.ask - s.bid) / c.par.pip_size

    def hold(*motivos: str) -> RespuestaCiclo:
        return RespuestaCiclo("HOLD", id_ciclo, motivos=list(motivos))

    if not par.habilitado:
        return await _responder(repo, id_ciclo, s, spread, hold("par deshabilitado"))
    if s.posicion != 0:
        return await _responder(repo, id_ciclo, s, spread, hold("posición abierta"))
    ahora = pd.Timestamp(s.hora_ts, unit="s")
    t = p.temporalidad
    velas = (await puente.velas(s.simbolo, t.nombre, p.velas))[["high", "low", "close"]]
    direccion = direccion_gatillo(velas, c.periodo_wilder)
    if direccion == 0:
        return await _responder(repo, id_ciclo, s, spread, hold("sin señal"))
    superior = _cerradas(await puente.velas(s.simbolo, t.superior, p.velas_superior), t.duracion_superior, ahora)
    equity, _ = await puente.cuenta()
    inicio, maxima = await _estado_diario(repo, equity, ahora.date())
    estado = await estado_cuenta(puente, pares, s.simbolo, direccion, equity, inicio, maxima)
    cambio = float((await puente.velas(par.simbolo_eur, "H1", 1))["close"].iloc[-1])
    mercado = Mercado(velas, _adx(superior, c.periodo_wilder), ahora.hour, spread, s.ask if direccion == 1 else s.bid,
                      cambio, estado)
    d = decidir(mercado, c)
    if d.operacion is None or not d.operacion.ok:
        return await _responder(repo, id_ciclo, s, spread, hold(*d.motivos))
    o = d.operacion
    return await _responder(repo, id_ciclo, s, spread,
                            RespuestaCiclo(TIPOS[direccion], id_ciclo, o.lotes, o.sl_pips, o.tp_pips, o.precio_sl))
