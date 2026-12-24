"""GET /salud, sin token: cada comprobación en menos de `timeout_s`; 200 si pasan todas, 503 si no. Solo dice cuál
falla, sin detalles ni datos de la cuenta."""
import asyncio
from typing import Awaitable, Callable, Mapping

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse

from src.application.puertos import PuenteMercado, Repositorio
from src.application.silencio import VigiaSilencio
from src.infrastructure.tareas import FALLOS_PASAJEROS

Comprobacion = Callable[[], Awaitable[bool]]


async def _pasa(comprobar: Comprobacion, timeout_s: float) -> bool:
    try:
        return bool(await asyncio.wait_for(comprobar(), timeout_s))
    except (asyncio.TimeoutError, *FALLOS_PASAJEROS):
        return False


def anadir_salud(app: FastAPI, comprobaciones: Mapping[str, Comprobacion], timeout_s: float) -> None:
    @app.get("/salud")
    async def salud() -> JSONResponse:
        estados = {nombre: await _pasa(c, timeout_s) for nombre, c in comprobaciones.items()}
        ok = all(estados.values())
        cuerpo = {"ok": ok, **{nombre: "ok" if e else "fallo" for nombre, e in estados.items()}}
        return JSONResponse(cuerpo, status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE)


def comprobaciones_salud(repo: Repositorio, puente: PuenteMercado, silencio: VigiaSilencio) -> dict[str, Comprobacion]:
    """La base responde, MT5 da la cuenta, el desfase del reloj es conocido y el EA no está callado."""
    async def base() -> bool:
        await repo.ping()
        return True

    async def mt5() -> bool:
        await puente.cuenta()
        return True

    async def reloj() -> bool:
        return await repo.leer_offset_reloj() is not None

    async def ciclo() -> bool:
        return await silencio.motivo() is None
    return {"base": base, "mt5": mt5, "reloj": reloj, "ciclo": ciclo}
