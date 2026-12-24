"""Raíz de composición: lee el .env, abre la BBDD y sirve la API del EA. `python -m src.infrastructure.api.arranque [ruta .env]`."""
import asyncio
import logging
import sys
import time
from pathlib import Path
from typing import Callable
from uuid import uuid4

import asyncpg
import uvicorn
from fastapi import FastAPI

from src.application.alertas import AlertasLimitadas
from src.application.reloj import VigiaReloj
from src.infrastructure.alertas_log import AlertasLog
from src.infrastructure.api.app import crear_app
from src.infrastructure.config import Config, cargar, leer_env
from src.infrastructure.mt5_directo import PuenteMt5Directo
from src.infrastructure.mt5_http import PuenteMt5Http
from src.infrastructure.repositorio_postgres import RepositorioPostgres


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


def app_desde_config(cfg: Config, pool: asyncpg.Pool) -> FastAPI:
    repo, alertas = RepositorioPostgres(pool), crear_alertas(cfg)
    return crear_app(repo, crear_puente(cfg), alertas, VigiaReloj(repo, alertas, cfg.reloj_tolerancia_min, time.time),
                     cfg.pares_ciclo(), cfg.parametros_ciclo(), cfg.riesgo.comision_por_lote_eur,
                     cfg.internal_token, lambda: uuid4().hex)


async def servir(cfg: Config) -> None:
    pool = await asyncpg.create_pool(cfg.database_url)
    try:
        servidor = uvicorn.Server(uvicorn.Config(app_desde_config(cfg, pool), host=cfg.api_host, port=cfg.api_puerto))
        await servidor.serve()
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(servir(cargar(leer_env(Path(sys.argv[1] if len(sys.argv) > 1 else ".env")))))
