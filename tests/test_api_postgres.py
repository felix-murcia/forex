"""Flujo completo del EA contra un Postgres desechable: predict -> prepare -> filled, y el reintento del cierre."""
import asyncio
import os
from pathlib import Path

import asyncpg
import httpx
import pytest

from falsos import sin_noticias, ONDAS, VELAS, VIGIA_INERTE, AlertasFalsas, PuenteFalso, ahora_tras, pares
from src.application.ordenes import ParametrosCierre, ParametrosOrden
from src.infrastructure.api.app import crear_app
from src.infrastructure.repositorio_postgres import RepositorioPostgres

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")
CABECERA = {"X-Internal-Token": "t"}


async def flujo():
    pool = await asyncpg.create_pool(URL, min_size=1, max_size=2)
    try:
        await pool.execute("TRUNCATE trade_outcomes, orders, audit_log, risk_account_state, "
                           "broker_clock_state, equity_snapshots RESTART IDENTITY CASCADE")
        for n in range(60, 160):
            app = crear_app(RepositorioPostgres(pool), PuenteFalso(ONDAS[:n]), AlertasFalsas(), VIGIA_INERTE, sin_noticias, pares(), VELAS, ParametrosCierre(5.0, 0.2, {"EURUSD": 0.0001}),
                            ParametrosOrden(10, 1, 48), "t",
                            lambda: f"ciclo-{n}")
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://v3") as c:
                precio = float(ONDAS[n - 1])
                r = (await c.post("/api/v1/ai/predict", headers=CABECERA, json={
                    "symbol": "EURUSD", "position": 0, "bid": precio, "ask": precio + 0.00005,
                    "mt5_time": ahora_tras(n)})).json()
                if r["decision"] == "HOLD":
                    continue
                orden = {"cycle_id": r["cycle_id"], "symbol": "EURUSD", "type": r["decision"], "entry": precio,
                         "sl": r["sl_price"], "tp": precio + (1 if r["decision"] == "BUY" else -1) * r["tp_pips"] * 0.0001,
                         "volume": r["volume"]}
                p = (await c.post("/v1/orders/prepare", headers=CABECERA, json=orden)).json()
                assert p["approved"] and p["order_db_id"] > 0, p
                cierre = {"symbol": "EURUSD", "entry_time": 1000, "exit_time": 2000, "pnl": 12.0, "pnl_pct": 1.2,
                          "direction": r["decision"], "sl_hit": False, "tp_hit": True, "exit_reason": "tp",
                          "deal_ticket": 77, "position_id": 88, "order_db_id": p["order_db_id"]}
                primero = (await c.post("/api/v1/ai/trade/filled", headers=CABECERA, json=cierre)).json()
                segundo = (await c.post("/api/v1/ai/trade/filled", headers=CABECERA, json=cierre)).json()
                filas = await pool.fetch("SELECT symbol, pnl, deal_ticket FROM trade_outcomes")
                estado = await pool.fetchval("SELECT status FROM orders WHERE id=$1", p["order_db_id"])
                eventos = {f["event"] for f in await pool.fetch("SELECT event FROM audit_log")}
                return primero, segundo, [dict(f) for f in filas], estado, eventos
        pytest.fail("ninguna vela produjo una señal")
    finally:
        await pool.close()


def test_el_flujo_del_ea_deja_orden_cierre_y_auditoria_en_la_bbdd():
    primero, segundo, filas, estado, eventos = asyncio.run(flujo())
    assert primero == {"status": "recorded"} and segundo == {"status": "duplicate"}
    assert len(filas) == 1 and filas[0]["deal_ticket"] == 77 and filas[0]["pnl"] < 12.0   # menos la comisión simulada
    assert estado == "filled"
    assert {"ai_predict_cycle", "order_approved", "trade_filled"} <= eventos


async def cierre_de_orden_de_legacy():
    pool = await asyncpg.create_pool(URL, min_size=1, max_size=2)
    try:
        await pool.execute("TRUNCATE trade_outcomes, orders, audit_log, risk_account_state, "
                           "broker_clock_state, equity_snapshots RESTART IDENTITY CASCADE")
        id_orden = await pool.fetchval(      # tal como la deja legacy al confirmar la apertura
            "INSERT INTO orders (cycle_id, symbol, type, entry, sl, tp, volume, status, mt5_order_id, mt5_position_id) "
            "VALUES ('legacy-1','EURUSD','SELL',1.10000,1.10500,1.09000,0.20,'placed','9001',9002) RETURNING id")
        app = crear_app(RepositorioPostgres(pool), PuenteFalso(ONDAS[:100]), AlertasFalsas(), VIGIA_INERTE, sin_noticias, pares(), VELAS, ParametrosCierre(5.0, 0.2, {"EURUSD": 0.0001}),
                            ParametrosOrden(10, 1, 48), "t",
                        lambda: "x")
        cierre = {"symbol": "EURUSD", "entry_time": 1000, "exit_time": 2000, "pnl": -8.0, "pnl_pct": -0.8,
                  "direction": "SELL", "sl_hit": True, "tp_hit": False, "exit_reason": "sl",
                  "deal_ticket": 5, "position_id": 9002, "order_db_id": id_orden}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://v3") as c:
            r = (await c.post("/api/v1/ai/trade/filled", headers=CABECERA, json=cierre)).json()
        estado = await pool.fetchval("SELECT status FROM orders WHERE id=$1", id_orden)
        fila = await pool.fetchrow("SELECT pnl, order_db_id FROM trade_outcomes")
        return r, estado, dict(fila), id_orden
    finally:
        await pool.close()


def test_v3_cierra_y_registra_una_operacion_que_abrio_legacy():
    r, estado, fila, id_orden = asyncio.run(cierre_de_orden_de_legacy())
    assert r == {"status": "recorded"} and estado == "filled"
    assert fila["order_db_id"] == id_orden and fila["pnl"] == pytest.approx(-8.0 - 0.2 * 5.0)
