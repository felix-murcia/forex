"""Tareas periódicas del servicio. Un fallo pasajero de MT5 o de la base (los que declaran sus adaptadores) se avisa
y la tarea sigue; cualquier otro error la para, y eso es una alerta crítica."""
import asyncio
from typing import Awaitable, Callable

import asyncpg
import httpx

from src.application.alertas import Nivel
from src.application.puertos import Alertas

# PuenteMt5Directo lanza RuntimeError si MT5 no responde; PuenteMt5Http, httpx.HTTPError; la base, PostgresError u OSError.
FALLOS_PASAJEROS = (RuntimeError, OSError, httpx.HTTPError, asyncpg.PostgresError)


async def repetir(cada_s: float, tarea: Callable[[], Awaitable], alertas: Alertas, componente: str,
                  dormir: Callable[[float], Awaitable] = asyncio.sleep) -> None:
    while True:
        try:
            await tarea()
        except FALLOS_PASAJEROS as fallo:
            alertas.avisar(Nivel.ERROR, componente, f"fallo pasajero, se reintenta: {fallo!r}")
        await dormir(cada_s)


def avisar_si_para(alertas: Alertas, componente: str) -> Callable[[asyncio.Task], None]:
    """Callback para `add_done_callback`: si la tarea acaba por un error (no al cancelarla), alerta crítica."""
    def al_acabar(t: asyncio.Task) -> None:
        if not t.cancelled() and t.exception() is not None:
            alertas.avisar(Nivel.CRITICO, componente, f"la tarea se ha parado: {t.exception()!r}")
    return al_acabar
