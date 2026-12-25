"""Contra un Postgres desechable: TEST_DATABASE_URL (sin él se saltan). Nunca contra la BBDD real."""
import asyncio
import os
from datetime import date, datetime, timezone
from pathlib import Path

import asyncpg
import pytest

from src.application.puertos import Cotizacion, OrdenNueva
from src.infrastructure.repositorio_postgres import RepositorioPostgres

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")
ESQUEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def correr(prueba):
    async def envoltorio():
        pool = await asyncpg.create_pool(URL, min_size=1, max_size=2)
        try:
            async with pool.acquire() as c:
                await c.execute("TRUNCATE trade_outcomes, orders, audit_log, risk_account_state, "
                                "broker_clock_state, equity_snapshots RESTART IDENTITY CASCADE")
            await prueba(RepositorioPostgres(pool), pool)
        finally:
            await pool.close()
    asyncio.run(envoltorio())


def hora(h):
    return datetime(2026, 1, 5, h, 0, tzinfo=timezone.utc)


def test_orden_nace_pending_y_se_confirma():
    async def prueba(repo, pool):
        id_ = await repo.registrar_orden(OrdenNueva("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.1))
        assert [o["id"] for o in await repo.ordenes_abiertas()] == [id_]
        await repo.confirmar_orden(id_, "777", 888)
        fila = (await repo.ordenes_abiertas())[0]
        assert fila["mt5_order_id"] == "777" and fila["mt5_position_id"] == 888
        await repo.cerrar_orden(id_)
        assert await repo.ordenes_abiertas() == []
    correr(prueba)


def test_cierre_se_guarda_una_sola_vez_por_deal():
    async def prueba(repo, pool):
        id_ = await repo.registrar_orden(OrdenNueva("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.1))
        datos = dict(symbol="EURUSD", direction="LONG", entry_time=hora(9), exit_time=hora(11), pnl=12.5,
                     pnl_pct=1.25, exit_reason="tp", deal_ticket=555, position_id=888, order_db_id=id_,
                     commission=0.5)
        assert await repo.registrar_cierre(**datos) is True
        assert await repo.registrar_cierre(**datos) is False   # el EA reintenta
        async with pool.acquire() as c:
            assert await c.fetchval("SELECT COUNT(*) FROM trade_outcomes") == 1
    correr(prueba)


def test_estado_de_cuenta_por_dia():
    async def prueba(repo, pool):
        assert await repo.leer_estado_cuenta() is None
        await repo.guardar_estado_cuenta(date(2026, 1, 5), 1000.0, 1010.0)
        assert await repo.leer_estado_cuenta() == (date(2026, 1, 5), 1000.0, 1010.0)
        await repo.guardar_estado_cuenta(date(2026, 1, 6), 990.0, 1010.0)
        assert (await repo.leer_estado_cuenta())[0] == date(2026, 1, 6)
    correr(prueba)


def test_auditoria_y_foto_de_equity():
    async def prueba(repo, pool):
        await repo.auditar("c1", "ai_predict_cycle", {"symbol": "EURUSD", "spread_pips": 0.3})
        await repo.foto_equity(1000.0, 990.0, 10.0)
        async with pool.acquire() as c:
            assert await c.fetchval("SELECT data->>'symbol' FROM audit_log WHERE cycle_id='c1'") == "EURUSD"
            assert float(await c.fetchval("SELECT equity FROM equity_snapshots")) == 1000.0
            assert await c.fetchval("SELECT source FROM equity_snapshots") == "v3"
    correr(prueba)


def test_offset_del_reloj_solo_acepta_valores_validos():
    async def prueba(repo, pool):
        assert await repo.leer_offset_reloj() is None
        await repo.guardar_offset_reloj(2, "medido")
        assert await repo.leer_offset_reloj() == 2
        with pytest.raises(asyncpg.CheckViolationError):
            await repo.guardar_offset_reloj(99, "roto")
    correr(prueba)


def test_orden_de_un_ciclo_y_su_volumen():
    async def prueba(repo, pool):
        assert await repo.existe_orden_ciclo("c1") is False
        id_ = await repo.registrar_orden(OrdenNueva("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.25))
        assert await repo.existe_orden_ciclo("c1") is True
        assert await repo.existe_orden_ciclo("c2") is False
        assert await repo.volumen_orden(id_) == 0.25
        assert await repo.volumen_orden(9999) is None
    correr(prueba)


def test_el_cierre_guarda_sl_tp_comision_y_precio_de_entrada():
    async def prueba(repo, pool):
        await repo.registrar_cierre(symbol="EURUSD", direction="SHORT", entry_time=hora(9), exit_time=hora(11),
                                    pnl=-4.0, pnl_pct=-0.4, exit_reason="sl", deal_ticket=1, position_id=2,
                                    order_db_id=None, commission=-0.7, fee=-0.1, sl_hit=True, tp_hit=False,
                                    entry_price=1.1)
        async with pool.acquire() as c:
            f = await c.fetchrow("SELECT sl_hit, tp_hit, fee, entry_price, commission FROM trade_outcomes")
        assert f["sl_hit"] is True and f["tp_hit"] is False
        assert float(f["fee"]) == -0.1 and float(f["entry_price"]) == 1.1 and float(f["commission"]) == -0.7
    correr(prueba)


def test_la_cotizacion_de_una_orden_sale_de_la_auditoria_de_su_ciclo():
    async def prueba(repo, pool):
        id_ = await repo.registrar_orden(OrdenNueva("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.1))
        assert await repo.cotizacion_orden(id_) is None
        await repo.auditar("c1", "ai_predict_cycle", {"symbol": "EURUSD", "bid": 1.1, "ask": 1.1001, "mt5_time": 5.0})
        assert await repo.cotizacion_orden(id_) == Cotizacion(1.1, 1.1001, 5.0)
        assert await repo.cotizacion_orden(id_ + 1) is None
    correr(prueba)


def test_entradas_vivas_del_par_y_cotizacion_del_ciclo():
    async def prueba(repo, pool):
        a = await repo.registrar_orden(OrdenNueva("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.1))
        await repo.registrar_orden(OrdenNueva("c2", "EURUSD", "SELL", 1.2, 1.21, 1.19, 0.1))
        await repo.registrar_orden(OrdenNueva("c3", "USDCHF", "BUY", 0.9, 0.89, 0.91, 0.1))
        await repo.cerrar_orden(a)
        async with pool.acquire() as c:
            await c.execute("UPDATE orders SET created_at = NOW() - INTERVAL '50 hours' WHERE cycle_id = 'c3'")
        assert await repo.entradas_vivas("EURUSD", 48) == [1.2]
        assert await repo.entradas_vivas("USDCHF", 48) == []
        await repo.auditar("c2", "ai_predict_cycle", {"bid": 1.2, "ask": 1.2001, "mt5_time": 7.0})
        assert await repo.cotizacion_ciclo("c2") == Cotizacion(1.2, 1.2001, 7.0) and await repo.cotizacion_ciclo("c9") is None
    correr(prueba)


def test_ultima_perdida_del_par_en_hora_del_broker():
    async def prueba(repo, pool):
        assert await repo.ultima_perdida("EURUSD") is None
        for ticket, (h, pnl, par) in enumerate([(9, -3.0, "EURUSD"), (11, -1.0, "EURUSD"), (12, 5.0, "EURUSD"),
                                                (13, -2.0, "USDCHF")]):
            await repo.registrar_cierre(symbol=par, direction="LONG", entry_time=hora(h - 1), exit_time=hora(h),
                                        pnl=pnl, pnl_pct=0.0, exit_reason="sl", deal_ticket=ticket)
        assert await repo.ultima_perdida("EURUSD") == hora(11).timestamp()
    correr(prueba)


def test_cierres_ausentes_auditados_son_las_ordenes_de_esa_auditoria():
    async def prueba(repo, pool):
        assert await repo.cierres_ausentes_auditados() == set()
        for ciclo, orden in (("c1", 100), ("c2", 100), ("c3", 103)):                 # repetida: un reinicio
            await repo.auditar(ciclo, "cierre_ausente", {"order_db_id": orden, "symbol": "EURUSD"})
        await repo.auditar("c4", "ai_predict_cycle", {"order_db_id": 7})
        assert await repo.cierres_ausentes_auditados() == {100, 103}
    correr(prueba)
