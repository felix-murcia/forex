"""Adaptador Postgres del puerto `Repositorio`, sobre las tablas de legacy (`db/schema.sql`).

`orders.status`: `pending` = abierta en MT5, `filled` = cerrada (el resultado vive en `trade_outcomes`)."""
import json
from datetime import date, datetime, timedelta, timezone
from typing import Optional

import asyncpg
import pandas as pd

from src.application.ordenes import DIRECCION
from src.application.puertos import Cotizacion, OrdenNueva, OrdenViva
from src.domain.registro_diario import CierreDia, ResumenEquity

CAMPOS_CIERRE = ("symbol", "direction", "entry_time", "exit_time", "pnl", "pnl_pct", "exit_reason", "deal_ticket",
                 "position_id", "order_db_id", "commission", "fee", "sl_hit", "tp_hit", "entry_price",
                 "slippage_pips", "quote_bid", "quote_ask", "quote_time")


class RepositorioPostgres:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def registrar_orden(self, o: OrdenNueva) -> int:
        return await self._pool.fetchval(
            "INSERT INTO orders (cycle_id, symbol, type, entry, sl, tp, volume, status) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,'pending') RETURNING id", o.ciclo, o.simbolo, o.tipo, o.entrada, o.sl, o.tp,
            o.volumen)

    async def existe_orden_ciclo(self, ciclo) -> bool:
        return await self._pool.fetchval(
            "SELECT EXISTS (SELECT 1 FROM orders WHERE cycle_id=$1 AND status IN ('pending','placed','filled'))", ciclo)

    async def volumen_orden(self, id_orden) -> Optional[float]:
        volumen = await self._pool.fetchval("SELECT volume FROM orders WHERE id=$1", id_orden)
        return None if volumen is None else float(volumen)

    async def confirmar_orden(self, id_orden, id_mt5, id_posicion) -> None:
        await self._pool.execute("UPDATE orders SET mt5_order_id=COALESCE($2, mt5_order_id), "
                                 "mt5_position_id=COALESCE($3, mt5_position_id) WHERE id=$1",
                                 id_orden, id_mt5, id_posicion)

    async def cerrar_orden(self, id_orden) -> None:
        await self._pool.execute("UPDATE orders SET status='filled' WHERE id=$1", id_orden)

    async def rechazar_orden_ciclo(self, ciclo) -> list[int]:
        filas = await self._pool.fetch(
            "UPDATE orders SET status='rejected' WHERE cycle_id=$1 AND status='pending' RETURNING id", ciclo)
        return [f["id"] for f in filas]

    async def cotizacion_orden(self, id_orden) -> Optional[Cotizacion]:
        """La que auditó `/predict` en el ciclo de la orden; None si no la hay (ciclos de antes de guardarla)."""
        f = await self._pool.fetchrow(
            "SELECT (a.data->>'bid')::float8 AS bid, (a.data->>'ask')::float8 AS ask, "
            "(a.data->>'mt5_time')::float8 AS hora FROM orders o JOIN audit_log a "
            "ON a.cycle_id = o.cycle_id AND a.event = 'ai_predict_cycle' WHERE o.id = $1 "
            "ORDER BY a.created_at DESC LIMIT 1", id_orden)
        if f is None or None in (f["bid"], f["ask"], f["hora"]):
            return None
        return Cotizacion(f["bid"], f["ask"], f["hora"])

    async def cotizacion_ciclo(self, ciclo) -> Optional[Cotizacion]:
        f = await self._pool.fetchrow(
            "SELECT (data->>'bid')::float8 AS bid, (data->>'ask')::float8 AS ask, (data->>'mt5_time')::float8 AS hora "
            "FROM audit_log WHERE cycle_id = $1 AND event = 'ai_predict_cycle' ORDER BY created_at DESC LIMIT 1", ciclo)
        if f is None or None in (f["bid"], f["ask"], f["hora"]):
            return None
        return Cotizacion(f["bid"], f["ask"], f["hora"])

    async def entradas_vivas(self, simbolo, edad_max_h) -> list[float]:
        filas = await self._pool.fetch(
            "SELECT entry FROM orders WHERE symbol = $1 AND status = 'pending' "
            "AND created_at >= NOW() - make_interval(secs => $2) ORDER BY id",
            simbolo, pd.Timedelta(hours=edad_max_h).total_seconds())
        return [float(f["entry"]) for f in filas]

    async def ordenes_abiertas(self) -> list[OrdenViva]:
        filas = await self._pool.fetch(
            "SELECT id, cycle_id, symbol, type, created_at FROM orders WHERE status='pending' ORDER BY id")
        return [OrdenViva(f["id"], f["cycle_id"], f["symbol"], DIRECCION[f["type"]], f["created_at"].timestamp())
                for f in filas]

    async def cierres_ausentes_auditados(self) -> set[int]:
        filas = await self._pool.fetch(
            "SELECT DISTINCT (data->>'order_db_id')::int AS id FROM audit_log WHERE event = 'cierre_ausente'")
        return {f["id"] for f in filas}

    async def registrar_cierre(self, **cierre) -> bool:
        """True si se guardó; False si ese `deal_ticket` ya estaba (el EA reintenta)."""
        columnas = [c for c in CAMPOS_CIERRE if c in cierre]
        sobran = set(cierre) - set(CAMPOS_CIERRE)
        if sobran:
            raise ValueError(f"campos de cierre desconocidos: {sorted(sobran)}")
        marcas = ",".join(f"${i + 1}" for i in range(len(columnas)))
        resultado = await self._pool.execute(
            f"INSERT INTO trade_outcomes ({','.join(columnas)}) VALUES ({marcas}) "
            "ON CONFLICT (deal_ticket) WHERE deal_ticket IS NOT NULL DO NOTHING", *(cierre[c] for c in columnas))
        return resultado.endswith(" 1")

    async def ultima_perdida(self, simbolo) -> Optional[float]:
        """`exit_time` lleva la hora del bróker en bruto: sus segundos son los del reloj del bróker."""
        cierre = await self._pool.fetchval(
            "SELECT max(exit_time) FROM trade_outcomes WHERE symbol=$1 AND pnl < 0", simbolo)
        return None if cierre is None else cierre.timestamp()

    async def leer_estado_cuenta(self) -> Optional[tuple[date, float, float]]:
        fila = await self._pool.fetchrow("SELECT day, daily_start_equity, peak_equity FROM risk_account_state")
        return None if fila is None else (fila["day"], fila["daily_start_equity"], fila["peak_equity"])

    async def guardar_estado_cuenta(self, dia, equity_inicio_dia, equity_maxima) -> None:
        await self._pool.execute(
            "INSERT INTO risk_account_state (id, day, daily_start_equity, peak_equity) VALUES (1,$1,$2,$3) "
            "ON CONFLICT (id) DO UPDATE SET day=$1, daily_start_equity=$2, peak_equity=$3, updated_at=NOW()",
            dia, equity_inicio_dia, equity_maxima)

    async def leer_offset_reloj(self) -> Optional[int]:
        return await self._pool.fetchval("SELECT offset_h FROM broker_clock_state")

    async def guardar_offset_reloj(self, horas, fuente) -> None:
        await self._pool.execute(
            "INSERT INTO broker_clock_state (id, offset_h, source) VALUES (1,$1,$2) "
            "ON CONFLICT (id) DO UPDATE SET offset_h=$1, source=$2, validated_at=NOW()", horas, fuente)

    async def auditar(self, ciclo, evento, datos) -> None:
        await self._pool.execute("INSERT INTO audit_log (cycle_id, event, data) VALUES ($1,$2,$3::jsonb)",
                                 ciclo, evento, json.dumps(datos))

    async def ultimo_ciclo_s(self) -> Optional[float]:
        hora = await self._pool.fetchval("SELECT max(created_at) FROM audit_log WHERE event = 'ai_predict_cycle'")
        return None if hora is None else hora.timestamp()

    async def ping(self) -> None:
        await self._pool.fetchval("SELECT 1")

    async def foto_equity(self, equity, balance, flotante) -> None:
        await self._pool.execute(
            "INSERT INTO equity_snapshots (equity, balance, floating, source) VALUES ($1,$2,$3,'v3')",
            equity, balance, flotante)

    async def cierres_dia(self, dia) -> list[CierreDia]:
        """`exit_time` lleva la hora del bróker en bruto: el día del bróker es su fecha tal cual."""
        inicio = datetime(dia.year, dia.month, dia.day, tzinfo=timezone.utc)
        filas = await self._pool.fetch(
            "SELECT t.symbol, t.pnl, a.data->>'estrategia' AS estrategia FROM trade_outcomes t "
            "LEFT JOIN orders o ON o.id = t.order_db_id "
            "LEFT JOIN audit_log a ON a.cycle_id = o.cycle_id AND a.event = 'ai_predict_cycle' "
            "WHERE t.exit_time >= $1 AND t.exit_time < $2 ORDER BY t.exit_time", inicio, inicio + timedelta(days=1))
        return [CierreDia(f["symbol"], float(f["pnl"]), f["estrategia"]) for f in filas]

    async def equity_dia(self, desde_utc_s, hasta_utc_s) -> Optional[ResumenEquity]:
        desde = datetime.fromtimestamp(desde_utc_s, tz=timezone.utc)
        hasta = datetime.fromtimestamp(hasta_utc_s, tz=timezone.utc)
        f = await self._pool.fetchrow(
            "SELECT (SELECT equity FROM equity_snapshots WHERE ts >= $1 AND ts < $2 ORDER BY ts DESC LIMIT 1) AS final, "
            "(SELECT min(equity) FROM equity_snapshots WHERE ts >= $1 AND ts < $2) AS minima, "
            "(SELECT max(equity) FROM equity_snapshots WHERE ts < $2) AS maxima", desde, hasta)
        if f["final"] is None:
            return None
        return ResumenEquity(float(f["final"]), float(f["minima"]), float(f["maxima"]))
