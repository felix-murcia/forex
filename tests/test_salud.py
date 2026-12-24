import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.infrastructure.api.salud import anadir_salud


async def bien():
    return True


async def mal():
    return False


async def rota():
    raise RuntimeError("MT5 no responde")


async def lenta():
    await asyncio.sleep(1.0)
    return True


def salud(comprobaciones):
    app = FastAPI()
    anadir_salud(app, comprobaciones, timeout_s=0.05)
    return TestClient(app).get("/salud")


def test_todo_bien_es_200():
    r = salud({"base": bien, "mt5": bien})
    assert r.status_code == 200 and r.json() == {"ok": True, "base": "ok", "mt5": "ok"}


def test_una_comprobacion_que_falla_falla_o_tarda_es_503_y_dice_cual():
    r = salud({"base": bien, "reloj": mal, "mt5": rota, "ciclo": lenta})
    assert r.status_code == 503
    assert r.json() == {"ok": False, "base": "ok", "reloj": "fallo", "mt5": "fallo", "ciclo": "fallo"}
