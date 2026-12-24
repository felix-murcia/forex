"""Ciclo de decisión que dispara el EA (/predict): mercado + cuenta -> sentido, filtros y riesgo -> orden o HOLD.

Se opera en la temporalidad de `.env` (H1 o H4) y se decide en cada consulta del EA con la vela en formación,
como el probador; el sentido (DI dominante) y los filtros salen de esas mismas velas. No hay gatillo. Nunca se pide
cerrar: solo SL/TP cierran una posición.

En los minutos tras el cierre de ciertas velas H4 se prueba antes la entrada en contra de la ruptura H4; si no abre,
decide la entrada de siempre. La auditoría dice cuál (`estrategia`).
"""
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Mapping, Optional

import pandas as pd

from src.application.decision import Configuracion, Decision, Mercado, decidir, decidir_ruptura
from src.application.puertos import PuenteMercado, Repositorio
from src.domain.cuenta import EstadoCuenta, Posicion, riesgo_posicion_eur
from src.domain.lectura import Lectura, leer
from src.domain.ruptura import ParametrosRuptura, cerradas, direccion_contra_ruptura, en_ventana
from src.domain.sentido import sentido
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
    velas_h4: int               # velas H4 que se piden para la ruptura
    ruptura: ParametrosRuptura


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


async def _estado_diario(repo: Repositorio, equity: float, dia) -> tuple[float, float]:
    previo = await repo.leer_estado_cuenta()
    inicio = float(previo[1]) if previo and previo[0] == dia else equity
    maxima = max(float(previo[2]), equity) if previo else equity
    await repo.guardar_estado_cuenta(dia, inicio, maxima)
    return inicio, maxima


async def _riesgo_posicion_eur(puente: PuenteMercado, pares: Mapping[str, ParCiclo], p: Posicion,
                               equity: float, riesgo_pct: float) -> float:
    """El ciclo solo trae el cambio, y solo si hace falta; la cuenta es del dominio."""
    par = pares.get(p.simbolo)
    if par is None or p.sl <= 0:
        return riesgo_posicion_eur(p, None, None, equity * riesgo_pct)
    cambio = float((await puente.velas(par.simbolo_eur, "H1", 1))["close"].iloc[-1])
    return riesgo_posicion_eur(p, par.configuracion.par, cambio, equity * riesgo_pct)


async def estado_cuenta(puente: PuenteMercado, pares: Mapping[str, ParCiclo], simbolo: str, direccion: int,
                        equity: float, inicio_dia: float, maxima: float) -> EstadoCuenta:
    """Cuenta con las posiciones que MT5 tiene abiertas (todas, también las de otro magic) y su riesgo en euros."""
    abiertas = await puente.posiciones()
    riesgo_pct = pares[simbolo].configuracion.par.riesgo_pct
    riesgo = sum([await _riesgo_posicion_eur(puente, pares, p, equity, riesgo_pct) for p in abiertas])
    return EstadoCuenta(equity, inicio_dia, maxima, sum(p.simbolo == simbolo for p in abiertas), len(abiertas),
                        sum(p.direccion == direccion for p in abiertas), riesgo)


async def _responder(repo: Repositorio, id_ciclo: str, s: SolicitudCiclo, spread_pips: Optional[float],
                     respuesta: RespuestaCiclo, **extra) -> RespuestaCiclo:
    await repo.auditar(id_ciclo, "ai_predict_cycle", {"symbol": s.simbolo, "decision": respuesta.decision,
                                                      "reasons": respuesta.motivos, "spread_pips": spread_pips,
                                                      "bid": s.bid, "ask": s.ask, "mt5_time": s.hora_ts, **extra})
    return respuesta


def _orden(id_ciclo: str, d: Decision) -> RespuestaCiclo:
    o = d.operacion
    return RespuestaCiclo(TIPOS[d.direccion], id_ciclo, o.lotes, o.sl_pips, o.tp_pips, o.precio_sl)


def _abre(d: Decision) -> bool:
    return d.operacion is not None and d.operacion.ok


async def _mercado(repo: Repositorio, puente: PuenteMercado, pares: Mapping[str, ParCiclo], s: SolicitudCiclo,
                   spread: float, ahora: pd.Timestamp, velas: pd.DataFrame, lectura: Lectura, direccion: int) -> Mercado:
    par = pares[s.simbolo]
    equity, _ = await puente.cuenta()
    inicio, maxima = await _estado_diario(repo, equity, ahora.date())
    estado = await estado_cuenta(puente, pares, s.simbolo, direccion, equity, inicio, maxima)
    cambio = float((await puente.velas(par.simbolo_eur, "H1", 1))["close"].iloc[-1])
    return Mercado(velas, lectura, ahora.hour, spread, s.ask if direccion == 1 else s.bid, cambio, estado)


async def _ruptura(repo: Repositorio, puente: PuenteMercado, pares: Mapping[str, ParCiclo], p: ParametrosCiclo,
                   s: SolicitudCiclo, spread: float, ahora: pd.Timestamp) -> Decision:
    h4 = (await puente.velas(s.simbolo, "H4", p.velas_h4))[["high", "low", "close"]]
    direccion = direccion_contra_ruptura(h4, ahora, p.ruptura)
    if direccion is None:
        return Decision(0, None, ["sin dato: velas H4"], None)
    if direccion == 0:
        return Decision(0, None, ["sin ruptura"], None)
    c = pares[s.simbolo].configuracion
    h4 = cerradas(h4, ahora)
    mercado = await _mercado(repo, puente, pares, s, spread, ahora, h4, leer(h4, c.lectura), direccion)
    return decidir_ruptura(mercado, direccion, c, p.ruptura)


async def ciclo(repo: Repositorio, puente: PuenteMercado, noticias: Callable[[str], Awaitable[Optional[str]]],
                pares: Mapping[str, ParCiclo], p: ParametrosCiclo,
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
    noticia = await noticias(s.simbolo)        # antes de la ruptura H4 y de la DI: vale para las dos
    if noticia is not None:
        return await _responder(repo, id_ciclo, s, spread, hold(noticia))
    ahora = pd.Timestamp(s.hora_ts, unit="s")
    extra = {"estrategia": "di"}
    if en_ventana(ahora, p.ruptura):
        r = await _ruptura(repo, puente, pares, p, s, spread, ahora)
        if _abre(r):
            return await _responder(repo, id_ciclo, s, spread, _orden(id_ciclo, r), estrategia="ruptura_h4")
        extra["ruptura_h4"] = r.motivos
    velas = (await puente.velas(s.simbolo, p.temporalidad.nombre, p.velas))[["high", "low", "close"]]
    lectura = leer(velas, c.lectura)           # una sola vez: la piden el sentido, el ask o bid y la decisión
    direccion = sentido(lectura)
    if direccion == 0:
        return await _responder(repo, id_ciclo, s, spread, hold("sin dirección"), **extra)
    d = decidir(await _mercado(repo, puente, pares, s, spread, ahora, velas, lectura, direccion), c)
    if not _abre(d):
        return await _responder(repo, id_ciclo, s, spread, hold(*d.motivos), **extra)
    return await _responder(repo, id_ciclo, s, spread, _orden(id_ciclo, d), **extra)
