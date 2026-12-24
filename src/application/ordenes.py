"""Casos de uso de las órdenes: aprobar la apertura (gate del EA) y registrar el cierre. Sin I/O propio."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Mapping, Optional, Protocol

from src.application.ciclo import EquityDia, LectorCuenta, ParCiclo
from src.application.alertas import Nivel
from src.application.puertos import Alertas, Auditoria, Cotizacion, EstadoDiario, OrdenNueva, Ordenes, PuenteMercado
from src.domain.cuenta import motivos_cuenta, pnl_inverosimil
from src.domain.ejecucion import distancia_pips

DIRECCION = {"BUY": 1, "SELL": -1}
TIPOS = tuple(DIRECCION)
DIRECCIONES = {"LONG": "LONG", "BUY": "LONG", "SHORT": "SHORT", "SELL": "SHORT"}
MOTIVOS_SALIDA = ("sl", "tp", "manual", "news", "signal_end", "ea")


@dataclass(frozen=True)
class SolicitudOrden:
    ciclo: str
    simbolo: str
    tipo: str
    entrada: float
    sl: float
    tp: float
    volumen: float


@dataclass(frozen=True)
class ParametrosOrden:
    desvio_max_pips: float        # entrada frente al ask (compra) o bid (venta) que vio /predict en su ciclo
    duplicada_max_pips: float     # otra orden viva del par a esta distancia o menos es la misma
    edad_max_h: float             # antigüedad máxima de una orden viva para el duplicado


@dataclass(frozen=True)
class RespuestaOrden:
    aprobada: bool
    id_orden: Optional[int] = None
    volumen_aprobado: Optional[float] = None
    motivo: str = ""


def _geometria_valida(s: SolicitudOrden) -> bool:
    signo = 1 if s.tipo == "BUY" else -1
    return signo * (s.entrada - s.sl) > 0 and signo * (s.tp - s.entrada) > 0


def _rechazo_de_par(par: Optional[ParCiclo], ya_existe: bool) -> str:
    if par is None:
        return "par_no_configurado"
    if not par.habilitado:
        return "par_deshabilitado"
    return "ciclo_ya_tiene_orden" if ya_existe else ""


def _rechazo_de_forma(s: SolicitudOrden) -> str:
    if s.volumen <= 0:
        return "volumen_invalido"
    return "" if _geometria_valida(s) else "geometria_invalida"


def _rechazo_de_solicitud(s: SolicitudOrden, par: Optional[ParCiclo], ya_existe: bool) -> str:
    if s.tipo not in TIPOS:
        return "tipo_invalido"
    return _rechazo_de_par(par, ya_existe) or _rechazo_de_forma(s)


class RepoAprobacion(Ordenes, EstadoDiario, Auditoria, Protocol):
    """Lo que aprobar una orden pide a la persistencia."""


class RepoCierre(Ordenes, Auditoria, Protocol):
    """Lo que registrar un cierre o una decisión del EA pide a la persistencia."""


async def _rechazo_de_mercado(repo: Ordenes, par: ParCiclo, p: ParametrosOrden, s: SolicitudOrden) -> str:
    """La entrada debe estar cerca del precio de su ciclo y no repetir otra orden viva del par (cubre el hueco entre
    aprobar y ver la posición en MT5)."""
    pip = par.configuracion.par.pip_size
    q = await repo.cotizacion_ciclo(s.ciclo)
    if q is None:
        return "sin dato: cotización del ciclo"
    referencia = q.ask if s.tipo == "BUY" else q.bid
    if distancia_pips(s.entrada, referencia, pip) > p.desvio_max_pips:
        return f"precio_fuera_de_mercado: {s.entrada} frente a {referencia}"
    entradas = await repo.entradas_vivas(s.simbolo, p.edad_max_h)
    duplicada = any(distancia_pips(s.entrada, e, pip) <= p.duplicada_max_pips for e in entradas)
    return "orden_duplicada" if duplicada else ""


async def _rechazo_de_cuenta(repo: EstadoDiario, puente: PuenteMercado, pares: Mapping[str, ParCiclo],
                             s: SolicitudOrden) -> str:
    """Los límites de cuenta con el equity y las posiciones de ahora; el estado diario se lee, no se escribe."""
    equity, _ = await puente.cuenta()
    previo = await repo.leer_estado_cuenta()
    inicio, maxima = (equity, equity) if previo is None else (float(previo[1]), max(float(previo[2]), equity))
    estado = await LectorCuenta(puente, pares).estado(s.simbolo, DIRECCION[s.tipo], EquityDia(equity, inicio, maxima))
    motivos = motivos_cuenta(estado, pares[s.simbolo].configuracion.cuenta)
    return "cuenta: " + "; ".join(motivos) if motivos else ""


async def aprobar_orden(repo: RepoAprobacion, puente: PuenteMercado, pares: Mapping[str, ParCiclo], p: ParametrosOrden,
                        s: SolicitudOrden) -> RespuestaOrden:
    par = pares.get(s.simbolo)
    motivo = _rechazo_de_solicitud(s, par, await repo.existe_orden_ciclo(s.ciclo))
    motivo = motivo or await _rechazo_de_mercado(repo, par, p, s)
    motivo = motivo or await _rechazo_de_cuenta(repo, puente, pares, s)
    if motivo:
        await repo.auditar(s.ciclo, "order_rejected", {"reason": motivo, "symbol": s.simbolo})
        return RespuestaOrden(False, motivo=motivo)
    volumen = min(s.volumen, par.configuracion.par.lote_max)
    id_orden = await repo.registrar_orden(OrdenNueva(s.ciclo, s.simbolo, s.tipo, s.entrada, s.sl, s.tp, volumen))
    await repo.auditar(s.ciclo, "order_approved", {"symbol": s.simbolo, "type": s.tipo, "entry": s.entrada,
                                                   "sl": s.sl, "tp": s.tp, "volume": volumen,
                                                   "order_db_id": id_orden})
    return RespuestaOrden(True, id_orden, volumen)


@dataclass(frozen=True)
class Cierre:
    simbolo: str
    direccion: str
    entrada_ts: float          # reloj del bróker, en bruto
    salida_ts: float           # reloj del bróker, en bruto
    pnl: float
    pnl_pct: float
    motivo_salida: str
    sl_hit: bool
    tp_hit: bool
    deal_ticket: int
    position_id: Optional[int]
    order_db_id: Optional[int]
    precio_entrada: Optional[float]
    comision: float
    fee: float
    orden_mt5: Optional[int]   # ticket de MT5 de la orden de apertura
    magic_match: Optional[bool]       # el EA dice si la apertura lleva su magic; None si no lo informa
    magic_apertura: Optional[int]     # magic del deal de apertura, tal cual


@dataclass(frozen=True)
class ParametrosCierre:
    comision_por_lote_eur: float   # comisión simulada: el bróker demo no la cobra
    pnl_max_frac_equity: float     # un cierre que mueve más de esta fracción del equity va a cuarentena
    pip_precio: Mapping[str, float]   # tamaño del pip de cada par, para el deslizamiento


def _hora(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def _positivo(valor: Optional[int]) -> Optional[int]:
    return valor if valor is not None and valor > 0 else None


async def registrar_cierre(repo: RepoCierre, puente: PuenteMercado, alertas: Alertas, p: ParametrosCierre,
                           c: Cierre) -> str:
    """Devuelve `recorded`, `duplicate`, `quarantined` o `ignored_open_deal`. Un cierre incoherente no llega a
    `trade_outcomes`: alerta crítica y ValueError."""
    try:
        return await _registrar(repo, puente, alertas, p, c)
    except ValueError as error:
        alertas.avisar(Nivel.CRITICO, "cierres", f"cierre no guardado, deal {c.deal_ticket} {c.simbolo}: {error}")
        raise


async def _registrar(repo: RepoCierre, puente: PuenteMercado, alertas: Alertas, p: ParametrosCierre,
                     c: Cierre) -> str:
    if c.entrada_ts == c.salida_ts and c.pnl == 0 and c.pnl_pct == 0:
        return "ignored_open_deal"          # reporte de la apertura (DEAL_ENTRY_IN)
    salida = _salida_valida(c)
    equity, _ = await puente.cuenta()       # sin equity la petición falla y el EA reintenta: no se adivina
    if pnl_inverosimil(c.pnl, equity, p.pnl_max_frac_equity):
        await _cuarentena(repo, alertas, c, equity)
        estado = "quarantined"
    else:
        estado = "recorded" if await _guardar(repo, p, c, salida) else "duplicate"
    await _enlazar_orden(repo, alertas, c)
    await _marcar_manual(repo, c, estado)
    return estado


def motivos_manual(c: Cierre) -> list[str]:
    """Por qué un cierre es manual: la posición no la abrió el EA, o el EA la abrió y se cerró a mano."""
    return [m for m, si in (("apertura ajena", c.magic_match is False), ("cerrada a mano", c.motivo_salida == "manual"))
            if si]


async def _marcar_manual(repo: Auditoria, c: Cierre, estado: str) -> None:
    """Decisión 3: se guarda como cualquier cierre y queda marcado con `cierre_manual`, una vez (no en el reintento)."""
    motivos = motivos_manual(c)
    if estado == "recorded" and motivos:
        await repo.auditar(str(c.deal_ticket), "cierre_manual",
                           {"symbol": c.simbolo, "deal_ticket": c.deal_ticket, "order_db_id": c.order_db_id,
                            "motivos": motivos, "magic_match": c.magic_match, "opening_magic": c.magic_apertura})


def _salida_valida(c: Cierre) -> float:
    """La hora de salida del cierre (un segundo después de la entrada si coinciden); ValueError si es incoherente."""
    salida = c.entrada_ts + 1 if c.entrada_ts == c.salida_ts else c.salida_ts
    if salida <= c.entrada_ts:
        raise ValueError("la salida debe ser posterior a la entrada")
    if c.motivo_salida not in MOTIVOS_SALIDA:
        raise ValueError(f"motivo de salida desconocido: {c.motivo_salida}")
    if c.direccion.upper() not in DIRECCIONES:
        raise ValueError(f"dirección desconocida: {c.direccion}")
    if c.deal_ticket <= 0:
        raise ValueError("deal_ticket inválido")
    return salida


async def _cuarentena(repo: Auditoria, alertas: Alertas, c: Cierre, equity: float) -> None:
    """Se guarda aparte; si la escritura falla, falla la petición y el EA reintenta."""
    await repo.auditar(str(c.deal_ticket), "trade_quarantined", {**asdict(c), "equity": equity})
    alertas.avisar(Nivel.CRITICO, "cierres",
                   f"cierre en cuarentena, deal {c.deal_ticket} {c.simbolo}: pnl {c.pnl} con equity {equity}")


async def _guardar(repo: RepoCierre, p: ParametrosCierre, c: Cierre, salida: float) -> bool:
    volumen = await repo.volumen_orden(c.order_db_id) if c.order_db_id is not None else None
    simulada = (volumen or 0.0) * p.comision_por_lote_eur
    guardado = await repo.registrar_cierre(
        symbol=c.simbolo, direction=DIRECCIONES[c.direccion.upper()], entry_time=_hora(c.entrada_ts),
        exit_time=_hora(salida), pnl=c.pnl - simulada, pnl_pct=c.pnl_pct, exit_reason=c.motivo_salida,
        deal_ticket=c.deal_ticket, position_id=c.position_id, order_db_id=c.order_db_id,
        commission=c.comision - simulada, fee=c.fee, sl_hit=c.sl_hit, tp_hit=c.tp_hit,
        entry_price=c.precio_entrada, **await _cotizacion(repo, p, c))
    if guardado:
        await repo.auditar(str(c.deal_ticket), "trade_filled",
                           {"symbol": c.simbolo, "direction": c.direccion, "pnl": c.pnl - simulada,
                            "deal_ticket": c.deal_ticket, "position_id": c.position_id})
    return guardado


CAMPOS_COTIZACION = ("slippage_pips", "quote_bid", "quote_ask", "quote_time")


async def _cotizacion(repo: Ordenes, p: ParametrosCierre, c: Cierre) -> dict:
    """Bid, ask y hora de la decisión que abrió la orden, y el deslizamiento de la entrada. Sin dato, NULL: nunca 0."""
    q = await repo.cotizacion_orden(c.order_db_id) if c.order_db_id is not None else None
    if q is None:
        return dict.fromkeys(CAMPOS_COTIZACION)
    return {"slippage_pips": _deslizamiento(p, c, q), "quote_bid": q.bid, "quote_ask": q.ask,
            "quote_time": _hora(q.hora_s)}


def _deslizamiento(p: ParametrosCierre, c: Cierre, q: Cotizacion) -> Optional[float]:
    pip = p.pip_precio.get(c.simbolo)
    if c.precio_entrada is None or pip is None:
        return None
    referencia = q.ask if DIRECCIONES[c.direccion.upper()] == "LONG" else q.bid
    return distancia_pips(c.precio_entrada, referencia, pip)


async def _enlazar_orden(repo: Ordenes, alertas: Alertas, c: Cierre) -> None:
    """Guarda en la orden su ticket y su posición de MT5 y la cierra (idempotente). Sin `order_db_id` no se toca
    ninguna: casar por par y sentido podría asociar el cierre a otra orden (criterio de legacy)."""
    if c.order_db_id is None:
        alertas.avisar(Nivel.ERROR, "cierres", f"cierre sin su orden, deal {c.deal_ticket} {c.simbolo}, posición "
                                               f"{c.position_id}: la orden queda pendiente")
        return
    ticket = _positivo(c.orden_mt5)
    await repo.confirmar_orden(c.order_db_id, None if ticket is None else str(ticket), _positivo(c.position_id))
    await repo.cerrar_orden(c.order_db_id)


ACCIONES_FALLIDAS = ("error_buy", "error_sell")   # el EA tenía la orden aprobada y MT5 no la colocó


@dataclass(frozen=True)
class DecisionEa:
    ciclo: str
    simbolo: str
    accion: str
    datos: dict


async def registrar_decision_ea(repo: RepoCierre, alertas: Alertas, d: DecisionEa) -> None:
    """Se audita lo que hizo el EA. Si no pudo colocar la orden aprobada, la orden del ciclo pasa a `rejected`: si no,
    se quedaría `pending` para siempre."""
    await repo.auditar(d.ciclo, "ea_decision", d.datos)
    if d.accion not in ACCIONES_FALLIDAS:
        return
    rechazadas = await repo.rechazar_orden_ciclo(d.ciclo)
    alertas.avisar(Nivel.ERROR, "ordenes", f"el EA no pudo colocar la orden del ciclo {d.ciclo} ({d.simbolo}, "
                                           f"{d.accion}): rechazadas {rechazadas}")
