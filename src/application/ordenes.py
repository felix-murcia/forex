"""Casos de uso de las órdenes: aprobar la apertura (gate del EA) y registrar el cierre. Sin I/O propio."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping, Optional

from src.application.ciclo import ParCiclo, estado_cuenta
from src.application.alertas import Nivel
from src.application.puertos import Alertas, PuenteMercado, Repositorio
from src.domain.cuenta import motivos_cuenta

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
class RespuestaOrden:
    aprobada: bool
    id_orden: Optional[int] = None
    volumen_aprobado: Optional[float] = None
    motivo: str = ""


def _geometria_valida(s: SolicitudOrden) -> bool:
    signo = 1 if s.tipo == "BUY" else -1
    return signo * (s.entrada - s.sl) > 0 and signo * (s.tp - s.entrada) > 0


def _rechazo_de_solicitud(s: SolicitudOrden, par: Optional[ParCiclo], ya_existe: bool) -> str:
    if s.tipo not in TIPOS:
        return "tipo_invalido"
    if par is None:
        return "par_no_configurado"
    if not par.habilitado:
        return "par_deshabilitado"
    if ya_existe:
        return "ciclo_ya_tiene_orden"
    if s.volumen <= 0:
        return "volumen_invalido"
    return "" if _geometria_valida(s) else "geometria_invalida"


async def _rechazo_de_cuenta(repo: Repositorio, puente: PuenteMercado, pares: Mapping[str, ParCiclo],
                             s: SolicitudOrden) -> str:
    """Los límites de cuenta con el equity y las posiciones de ahora; el estado diario se lee, no se escribe."""
    equity, _ = await puente.cuenta()
    previo = await repo.leer_estado_cuenta()
    inicio, maxima = (equity, equity) if previo is None else (float(previo[1]), max(float(previo[2]), equity))
    estado = await estado_cuenta(puente, pares, s.simbolo, DIRECCION[s.tipo], equity, inicio, maxima)
    motivos = motivos_cuenta(estado, pares[s.simbolo].configuracion.cuenta)
    return "cuenta: " + "; ".join(motivos) if motivos else ""


async def aprobar_orden(repo: Repositorio, puente: PuenteMercado, pares: Mapping[str, ParCiclo],
                        s: SolicitudOrden) -> RespuestaOrden:
    par = pares.get(s.simbolo)
    motivo = _rechazo_de_solicitud(s, par, await repo.existe_orden_ciclo(s.ciclo))
    motivo = motivo or await _rechazo_de_cuenta(repo, puente, pares, s)
    if motivo:
        await repo.auditar(s.ciclo, "order_rejected", {"reason": motivo, "symbol": s.simbolo})
        return RespuestaOrden(False, motivo=motivo)
    volumen = min(s.volumen, par.configuracion.par.lote_max)
    id_orden = await repo.registrar_orden(s.ciclo, s.simbolo, s.tipo, s.entrada, s.sl, s.tp, volumen)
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


def _hora(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)


async def registrar_cierre(repo: Repositorio, alertas: Alertas, comision_por_lote_eur: float, c: Cierre) -> str:
    """Devuelve `recorded`, `duplicate` o `ignored_open_deal`. Un cierre incoherente no llega a `trade_outcomes`:
    alerta crítica y ValueError."""
    try:
        return await _registrar(repo, comision_por_lote_eur, c)
    except ValueError as error:
        alertas.avisar(Nivel.CRITICO, "cierres", f"cierre no guardado, deal {c.deal_ticket} {c.simbolo}: {error}")
        raise


async def _registrar(repo: Repositorio, comision_por_lote_eur: float, c: Cierre) -> str:
    if c.entrada_ts == c.salida_ts and c.pnl == 0 and c.pnl_pct == 0:
        return "ignored_open_deal"          # reporte de la apertura (DEAL_ENTRY_IN)
    salida = c.entrada_ts + 1 if c.entrada_ts == c.salida_ts else c.salida_ts
    if salida <= c.entrada_ts:
        raise ValueError("la salida debe ser posterior a la entrada")
    if c.motivo_salida not in MOTIVOS_SALIDA:
        raise ValueError(f"motivo de salida desconocido: {c.motivo_salida}")
    if c.direccion.upper() not in DIRECCIONES:
        raise ValueError(f"dirección desconocida: {c.direccion}")
    if c.deal_ticket <= 0:
        raise ValueError("deal_ticket inválido")
    volumen = await repo.volumen_orden(c.order_db_id) if c.order_db_id is not None else None
    simulada = (volumen or 0.0) * comision_por_lote_eur   # el bróker demo no cobra comisión
    guardado = await repo.registrar_cierre(
        symbol=c.simbolo, direction=DIRECCIONES[c.direccion.upper()], entry_time=_hora(c.entrada_ts),
        exit_time=_hora(salida), pnl=c.pnl - simulada, pnl_pct=c.pnl_pct, exit_reason=c.motivo_salida,
        deal_ticket=c.deal_ticket, position_id=c.position_id, order_db_id=c.order_db_id,
        commission=c.comision - simulada, fee=c.fee, sl_hit=c.sl_hit, tp_hit=c.tp_hit,
        entry_price=c.precio_entrada)
    if c.order_db_id is not None:
        await repo.cerrar_orden(c.order_db_id)      # por si el reporte de apertura no llegó; idempotente
    if not guardado:
        return "duplicate"
    await repo.auditar(str(c.deal_ticket), "trade_filled",
                       {"symbol": c.simbolo, "direction": c.direccion, "pnl": c.pnl - simulada,
                        "deal_ticket": c.deal_ticket, "position_id": c.position_id})
    return "recorded"
