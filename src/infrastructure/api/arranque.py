"""Raíz de composición: lee el .env, abre la BBDD y sirve la API del EA. `python -m src.infrastructure.api.arranque [ruta .env]`."""
import asyncio
import logging
import sys
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Awaitable, Callable
from uuid import uuid4

import asyncpg
import pandas as pd
import uvicorn
from fastapi import FastAPI

from src.application.alertas import AlertasLimitadas
from src.application.ciclo import Ciclo
from src.application.conciliacion import Conciliador
from src.application.noticias import VigiaNoticias
from src.application.ordenes import aprobar_orden, registrar_cierre, registrar_decision_ea
from src.application.registro_diario import RegistroDiario, foto_equity
from src.application.reloj import VigiaReloj
from src.application.silencio import VigiaSilencio
from src.infrastructure.alertas_log import AlertasLog
from src.infrastructure.api.app import CasosEa, crear_app
from src.infrastructure.api.salud import anadir_salud, comprobaciones_salud
from src.infrastructure.calendario_ff import CalendarioFF
from src.infrastructure.config.entorno import leer_env
from src.infrastructure.config.montaje import Config, cargar
from src.infrastructure.mt5_directo import PuenteMt5Directo
from src.infrastructure.mt5_http import PuenteMt5Http
from src.infrastructure.registro import configurar_log
from src.infrastructure.registro_jsonl import RegistroJsonl
from src.infrastructure.repositorio_postgres import RepositorioPostgres
from src.infrastructure.tareas import avisar_si_para, repetir


def _importar_mt5():
    import MetaTrader5  # solo existe en Windows
    return MetaTrader5


def crear_puente(cfg: Config, importar_mt5: Callable = _importar_mt5):
    if cfg.mt5_puente == "http":
        return PuenteMt5Http(cfg.mt5_http_url, cfg.mt5_http_timeout_s)
    if cfg.mt5_puente == "directo":
        mt5 = importar_mt5()
        if not mt5.initialize():
            raise RuntimeError(f"MT5 no inicia: {mt5.last_error()}")
        return PuenteMt5Directo(mt5)
    raise ValueError(f"MT5_PUENTE debe ser http o directo, no {cfg.mt5_puente!r}")


def crear_alertas(cfg: Config) -> AlertasLimitadas:
    """Alertas al logger `alertas`; llegan al log rotado de V3 (`registro.configurar_log`)."""
    logger = logging.getLogger("alertas")
    logger.setLevel(logging.WARNING)
    return AlertasLimitadas(AlertasLog(logger), cfg.alerta_ventana_s, time.monotonic)


@dataclass(frozen=True)
class Montaje:
    app: FastAPI
    conciliar: Conciliador
    noticias: VigiaNoticias
    silencio: VigiaSilencio
    equity: Callable[[], Awaitable[None]]      # foto de equity y, si toca, la línea del registro diario
    puente: object
    alertas: AlertasLimitadas


def montar(cfg: Config, pool: asyncpg.Pool) -> Montaje:
    """Un solo repositorio, un solo puente y unas solas alertas para la API y las tareas periódicas."""
    repo, alertas, puente = RepositorioPostgres(pool), crear_alertas(cfg), crear_puente(cfg)
    noticias = VigiaNoticias(CalendarioFF(cfg.noticias_url, cfg.noticias_timeout_s), alertas, cfg.parametros_noticias(),
                             time.time)
    pares = cfg.pares_ciclo()
    casos = CasosEa(VigiaReloj(repo, alertas, cfg.reloj_tolerancia_min, time.time),
                    Ciclo(repo, puente, noticias, pares, cfg.parametros_ciclo()),
                    partial(aprobar_orden, repo, puente, pares, cfg.parametros_orden()),
                    partial(registrar_cierre, repo, puente, alertas, cfg.parametros_cierre()),
                    partial(registrar_decision_ea, repo, alertas))
    app = crear_app(casos, cfg.internal_token, lambda: uuid4().hex)
    conciliar = Conciliador(repo, puente, alertas, cfg.conciliacion_gracia_min, time.time)
    silencio = VigiaSilencio(repo, alertas, cfg.parametros_silencio(), time.time)
    anadir_salud(app, comprobaciones_salud(repo, puente, silencio), cfg.salud_timeout_s)
    registro = RegistroDiario(repo, RegistroJsonl(cfg.registro_diario_ruta), alertas,
                              (cfg.mercado_cierre, cfg.mercado_apertura), time.time)

    async def equity() -> None:
        await foto_equity(puente, repo)
        await registro()
    return Montaje(app, conciliar, noticias, silencio, equity, puente, alertas)


def app_desde_config(cfg: Config, pool: asyncpg.Pool) -> FastAPI:
    return montar(cfg, pool).app


def _tarea(cada_min: float, tarea, alertas: AlertasLimitadas, componente: str) -> asyncio.Task:
    cada_s = pd.Timedelta(minutes=cada_min).total_seconds()
    t = asyncio.create_task(repetir(cada_s, tarea, alertas, componente))
    t.add_done_callback(avisar_si_para(alertas, componente))
    return t


async def servir(cfg: Config) -> None:
    configurar_log(cfg.log_ruta, cfg.log_max_bytes, cfg.log_copias)
    pool = await asyncpg.create_pool(cfg.database_url)
    m = montar(cfg, pool)
    tareas = [_tarea(cfg.conciliacion_cada_min, m.conciliar, m.alertas, "conciliacion"),
              _tarea(cfg.silencio_cada_min, m.silencio, m.alertas, "silencio"),
              _tarea(cfg.equity_foto_cada_min, m.equity, m.alertas, "equity")]
    try:
        config = uvicorn.Config(m.app, host=cfg.api_host, port=cfg.api_puerto, log_config=None)  # todo al log rotado
        await uvicorn.Server(config).serve()
    finally:
        for t in tareas:
            t.cancel()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(servir(cargar(leer_env(Path(sys.argv[1] if len(sys.argv) > 1 else ".env")))))
