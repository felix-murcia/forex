"""Ciclo de decisión que dispara el EA (/predict): mercado + cuenta -> sentido, filtros y riesgo -> orden o HOLD.

Se opera en la temporalidad de `.env` (H1 o H4) y se decide en cada consulta del EA con la vela en formación,
como el probador; el sentido (DI dominante) y los filtros salen de esas mismas velas. No hay gatillo. Nunca se pide
cerrar: solo SL/TP cierran una posición.

En los minutos tras el cierre de ciertas velas H4 se prueba antes la entrada en contra de la ruptura H4; si no abre,
decide la entrada de siempre. La auditoría dice cuál (`estrategia`).
"""
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Mapping, Optional, Protocol

import pandas as pd

from src.application.decision import Configuracion, Decision, Mercado, decidir, decidir_ruptura
from src.application.puertos import Auditoria, EstadoDiario, HistorialCierres, PuenteMercado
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


@dataclass(frozen=True)
class EquityDia:
    actual: float
    inicio_dia: float
    maxima: float


@dataclass(frozen=True)
class _Consulta:
    """Una consulta del EA ya situada: su ciclo, el spread en pips (None si el par no está configurado) y la hora."""
    id_ciclo: str
    s: SolicitudCiclo
    spread: Optional[float]
    ahora: pd.Timestamp


class RepoCiclo(Auditoria, EstadoDiario, HistorialCierres, Protocol):
    """Lo único que el ciclo pide a la persistencia."""


class LectorCuenta:
    """La cuenta con las posiciones que MT5 tiene abiertas (todas, también las de otro magic) y su riesgo en euros."""

    def __init__(self, puente: PuenteMercado, pares: Mapping[str, ParCiclo]):
        self._puente, self._pares = puente, pares

    async def cambio(self, simbolo: str) -> float:
        """Unidades de la divisa de cotización de `simbolo` por 1 EUR: el cierre de la H1 en curso de su cruce."""
        return float((await self._puente.velas(self._pares[simbolo].simbolo_eur, "H1", 1))["close"].iloc[-1])

    async def _riesgo_eur(self, p: Posicion, equity: float, riesgo_pct: float) -> float:
        """El ciclo solo trae el cambio, y solo si hace falta; la cuenta es del dominio."""
        par = self._pares.get(p.simbolo)
        if par is None or p.sl <= 0:
            return riesgo_posicion_eur(p, None, None, equity * riesgo_pct)
        return riesgo_posicion_eur(p, par.configuracion.par, await self.cambio(p.simbolo), equity * riesgo_pct)

    async def estado(self, simbolo: str, direccion: int, e: EquityDia) -> EstadoCuenta:
        abiertas = await self._puente.posiciones()
        riesgo_pct = self._pares[simbolo].configuracion.par.riesgo_pct
        riesgo = sum([await self._riesgo_eur(p, e.actual, riesgo_pct) for p in abiertas])
        return EstadoCuenta(e.actual, e.inicio_dia, e.maxima, sum(p.simbolo == simbolo for p in abiertas),
                            len(abiertas), sum(p.direccion == direccion for p in abiertas), riesgo)


def _orden(id_ciclo: str, d: Decision) -> RespuestaCiclo:
    o = d.operacion
    return RespuestaCiclo(TIPOS[d.direccion], id_ciclo, o.lotes, o.sl_pips, o.tp_pips, o.precio_sl)


def _hold(id_ciclo: str, *motivos: str) -> RespuestaCiclo:
    return RespuestaCiclo("HOLD", id_ciclo, motivos=list(motivos))


def _abre(d: Decision) -> bool:
    return d.operacion is not None and d.operacion.ok


class Ciclo:
    """El caso de uso de `/predict`: `await Ciclo(...)(id_ciclo, solicitud)`."""

    def __init__(self, repo: RepoCiclo, puente: PuenteMercado, noticias: Callable[[str], Awaitable[Optional[str]]],
                 pares: Mapping[str, ParCiclo], p: ParametrosCiclo):
        self._repo, self._puente, self._noticias, self._pares, self._p = repo, puente, noticias, pares, p
        self._cuenta = LectorCuenta(puente, pares)

    async def __call__(self, id_ciclo: str, s: SolicitudCiclo) -> RespuestaCiclo:
        q = self._consulta(id_ciclo, s)
        motivo = self._rechazo_previo(s) or await self._noticias(s.simbolo)   # antes de la ruptura y de la DI
        if motivo is not None:
            return await self._responder(q, _hold(id_ciclo, motivo))
        extra = {"estrategia": "di"}
        if en_ventana(q.ahora, self._p.ruptura):
            r = await self._ruptura(q)
            if _abre(r):
                return await self._responder(q, _orden(id_ciclo, r), estrategia="ruptura_h4")
            extra["ruptura_h4"] = r.motivos
        d = await self._di(q)
        return await self._responder(q, _orden(id_ciclo, d) if _abre(d) else _hold(id_ciclo, *d.motivos), **extra)

    def _consulta(self, id_ciclo: str, s: SolicitudCiclo) -> _Consulta:
        par = self._pares.get(s.simbolo)
        spread = None if par is None else (s.ask - s.bid) / par.configuracion.par.pip_size
        return _Consulta(id_ciclo, s, spread, pd.Timestamp(s.hora_ts, unit="s"))

    def _rechazo_previo(self, s: SolicitudCiclo) -> Optional[str]:
        par = self._pares.get(s.simbolo)
        if par is None:
            return "par no configurado"
        if not par.habilitado:
            return "par deshabilitado"
        return "posición abierta" if s.posicion != 0 else None

    async def _estado_diario(self, equity: float, dia) -> EquityDia:
        previo = await self._repo.leer_estado_cuenta()
        inicio = float(previo[1]) if previo and previo[0] == dia else equity
        maxima = max(float(previo[2]), equity) if previo else equity
        await self._repo.guardar_estado_cuenta(dia, inicio, maxima)
        return EquityDia(equity, inicio, maxima)

    async def _mercado(self, q: _Consulta, velas: pd.DataFrame, lectura: Lectura, direccion: int) -> Mercado:
        equity, _ = await self._puente.cuenta()
        estado = await self._cuenta.estado(q.s.simbolo, direccion, await self._estado_diario(equity, q.ahora.date()))
        cambio = await self._cuenta.cambio(q.s.simbolo)
        precio = q.s.ask if direccion == 1 else q.s.bid
        perdida = await self._ultima_perdida(q.s.simbolo)
        return Mercado(velas, lectura, q.ahora, q.spread, precio, cambio, estado, perdida)

    async def _ultima_perdida(self, simbolo: str) -> Optional[pd.Timestamp]:
        """Solo se pregunta a la base si el bloqueo tras pérdida está activo."""
        if self._pares[simbolo].configuracion.bloqueo_perdida is None:
            return None
        cierre_s = await self._repo.ultima_perdida(simbolo)
        return None if cierre_s is None else pd.Timestamp(cierre_s, unit="s")

    async def _ruptura(self, q: _Consulta) -> Decision:
        p = self._p
        h4 = (await self._puente.velas(q.s.simbolo, "H4", p.velas_h4))[["high", "low", "close"]]
        direccion = direccion_contra_ruptura(h4, q.ahora, p.ruptura)
        if direccion is None:
            return Decision(0, None, ["sin dato: velas H4"], None)
        if direccion == 0:
            return Decision(0, None, ["sin ruptura"], None)
        c = self._pares[q.s.simbolo].configuracion
        h4 = cerradas(h4, q.ahora)
        return decidir_ruptura(await self._mercado(q, h4, leer(h4, c.lectura), direccion), direccion, c, p.ruptura)

    async def _di(self, q: _Consulta) -> Decision:
        c = self._pares[q.s.simbolo].configuracion
        velas = (await self._puente.velas(q.s.simbolo, self._p.temporalidad.nombre, self._p.velas))
        velas = velas[["high", "low", "close"]]
        lectura = leer(velas, c.lectura)           # una sola vez: la piden el sentido, el ask o bid y la decisión
        direccion = sentido(lectura)
        if direccion == 0:
            return Decision(0, None, ["sin dirección"], None)
        return decidir(await self._mercado(q, velas, lectura, direccion), c)

    async def _responder(self, q: _Consulta, respuesta: RespuestaCiclo, **extra) -> RespuestaCiclo:
        s = q.s
        await self._repo.auditar(q.id_ciclo, "ai_predict_cycle", {
            "symbol": s.simbolo, "decision": respuesta.decision, "reasons": respuesta.motivos,
            "spread_pips": q.spread, "bid": s.bid, "ask": s.ask, "mt5_time": s.hora_ts, **extra})
        return respuesta
