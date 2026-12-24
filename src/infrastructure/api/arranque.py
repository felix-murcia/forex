"""Raíz de composición: lee el .env, abre la BBDD y sirve la API del EA. `python -m src.infrastructure.api.arranque [ruta .env]`."""
import asyncio
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from uuid import uuid4

import asyncpg
import pandas as pd
import uvicorn
from fastapi import FastAPI

from src.application.alertas import AlertasLimitadas
from src.application.conciliacion import Conciliador
from src.application.noticias import VigiaNoticias
from src.application.reloj import VigiaReloj
from src.infrastructure.alertas_log import AlertasLog
from src.infrastructure.api.app import crear_app
from src.infrastructure.calendario_ff import CalendarioFF
from src.infrastructure.config import Config, cargar, leer_env
from src.infrastructure.mt5_directo import PuenteMt5Directo
from src.infrastructure.mt5_http import PuenteMt5Http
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
    """Alertas al logger `alertas`, en UTC, hacia stderr (la tarea programada lo lleva a su log)."""
    logger = logging.getLogger("alertas")
    if not logger.handlers:
        salida = logging.StreamHandler()
        formato = logging.Formatter("%(asctime)s UTC %(levelname)s %(message)s")
        formato.converter = time.gmtime
        salida.setFormatter(formato)
        logger.addHandler(salida)
        logger.setLevel(logging.WARNING)
    return AlertasLimitadas(AlertasLog(logger), cfg.alerta_ventana_s, time.monotonic)


@dataclass(frozen=True)
class Montaje:
    app: FastAPI
    conciliar: Conciliador
    noticias: VigiaNoticias
    puente: object
    alertas: AlertasLimitadas


def montar(cfg: Config, pool: asyncpg.Pool) -> Montaje:
    """Un solo repositorio, un solo puente y unas solas alertas para la API y las tareas periódicas."""
    repo, alertas, puente = RepositorioPostgres(pool), crear_alertas(cfg), crear_puente(cfg)
    noticias = VigiaNoticias(CalendarioFF(cfg.noticias_url, cfg.noticias_timeout_s), alertas, cfg.parametros_noticias(),
                             time.time)
    app = crear_app(repo, puente, alertas, VigiaReloj(repo, alertas, cfg.reloj_tolerancia_min, time.time), noticias,
                    cfg.pares_ciclo(), cfg.parametros_ciclo(), cfg.parametros_cierre(),
                    cfg.internal_token, lambda: uuid4().hex)
    conciliar = Conciliador(repo, puente, alertas, cfg.conciliacion_gracia_min, time.time)
    return Montaje(app, conciliar, noticias, puente, alertas)


def app_desde_config(cfg: Config, pool: asyncpg.Pool) -> FastAPI:
    return montar(cfg, pool).app


async def servir(cfg: Config) -> None:
    pool = await asyncpg.create_pool(cfg.database_url)
    m = montar(cfg, pool)
    cada_s = pd.Timedelta(minutes=cfg.conciliacion_cada_min).total_seconds()
    conciliacion = asyncio.create_task(repetir(cada_s, m.conciliar, m.alertas, "conciliacion"))
    conciliacion.add_done_callback(avisar_si_para(m.alertas, "conciliacion"))
    try:
        servidor = uvicorn.Server(uvicorn.Config(m.app, host=cfg.api_host, port=cfg.api_puerto))
        await servidor.serve()
    finally:
        conciliacion.cancel()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(servir(cargar(leer_env(Path(sys.argv[1] if len(sys.argv) > 1 else ".env")))))
