"""Adaptador HTTP del EA: las cuatro rutas que MT5 ya conoce. Traduce JSON a casos de uso y no decide nada."""
import hmac
from typing import Awaitable, Callable, Mapping, Optional

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

from src.application.ciclo import ParCiclo, ParametrosCiclo, SolicitudCiclo, ciclo
from src.application.ordenes import (Cierre, DecisionEa, ParametrosCierre, ParametrosOrden, SolicitudOrden, aprobar_orden,
                                     registrar_cierre, registrar_decision_ea)
from src.application.puertos import Alertas, PuenteMercado, Repositorio
from src.application.reloj import VigiaReloj


class PeticionPredict(BaseModel):
    symbol: str
    position: int
    bid: float
    ask: float
    mt5_time: float


class PeticionOrden(BaseModel):
    cycle_id: str
    symbol: str
    type: str
    entry: float
    sl: float
    tp: float
    volume: float


class PeticionCierre(BaseModel):
    symbol: str
    entry_time: float
    exit_time: float
    pnl: float
    pnl_pct: float
    direction: str
    sl_hit: bool
    tp_hit: bool
    exit_reason: str
    deal_ticket: int
    position_id: Optional[int] = None
    order_db_id: Optional[int] = None
    entry_price: Optional[float] = None
    commission: Optional[float] = None
    fee: Optional[float] = None
    opening_order_ticket: Optional[int] = None
    magic_match: Optional[bool] = None
    opening_magic: Optional[int] = None


class PeticionDecisionEa(BaseModel):
    cycle_id: str
    symbol: str
    received_decision: str
    action: str
    reason: Optional[str] = None
    raw_response: Optional[str] = None
    mt5_time: Optional[float] = None


def crear_app(repo: Repositorio, puente: PuenteMercado, alertas: Alertas, vigia_reloj: VigiaReloj,
              noticias: Callable[[str], Awaitable[Optional[str]]], pares: Mapping[str, ParCiclo], p: ParametrosCiclo,
              p_cierre: ParametrosCierre, p_orden: ParametrosOrden, token: str,
              nuevo_ciclo: Callable[[], str]) -> FastAPI:
    def autorizar(x_internal_token: Optional[str] = Header(default=None)) -> None:
        if x_internal_token is None or not hmac.compare_digest(x_internal_token, token):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token interno inválido")

    app, ea = FastAPI(), APIRouter(dependencies=[Depends(autorizar)])   # /salud se añade aparte, sin token

    @ea.post("/api/v1/ai/predict")
    async def predict(q: PeticionPredict) -> dict:
        await vigia_reloj(q.mt5_time)
        r = await ciclo(repo, puente, noticias, pares, p, nuevo_ciclo(),
                        SolicitudCiclo(q.symbol, q.position, q.bid, q.ask, q.mt5_time))
        return {"decision": r.decision, "cycle_id": r.ciclo, "volume": r.volumen, "sl_pips": r.sl_pips,
                "tp_pips": r.tp_pips, "sl_price": r.sl_precio, "reasons": r.motivos}

    @ea.post("/v1/orders/prepare")
    async def prepare(q: PeticionOrden) -> dict:
        r = await aprobar_orden(repo, puente, pares, p_orden,
                                SolicitudOrden(q.cycle_id, q.symbol, q.type, q.entry, q.sl, q.tp, q.volume))
        return {"approved": r.aprobada, "order_db_id": r.id_orden or 0,
                "approved_volume": r.volumen_aprobado or 0.0, "rejection_reason": r.motivo}

    @ea.post("/api/v1/ai/trade/filled")
    async def filled(q: PeticionCierre) -> dict:
        cierre = Cierre(q.symbol, q.direction, q.entry_time, q.exit_time, q.pnl, q.pnl_pct, q.exit_reason,
                        q.sl_hit, q.tp_hit, q.deal_ticket, q.position_id, q.order_db_id, q.entry_price,
                        q.commission or 0.0, q.fee or 0.0, q.opening_order_ticket, q.magic_match, q.opening_magic)
        try:
            return {"status": await registrar_cierre(repo, puente, alertas, p_cierre, cierre)}
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))

    @ea.post("/api/v1/ai/ea/decision")
    async def decision_ea(q: PeticionDecisionEa) -> dict:
        await registrar_decision_ea(repo, alertas, DecisionEa(q.cycle_id, q.symbol, q.action,
                                                              q.model_dump(exclude={"cycle_id"})))
        return {"status": "ok"}

    app.include_router(ea)
    return app
